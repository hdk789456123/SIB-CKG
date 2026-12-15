# R5调用故障根因与处置（AI-R5-003）

结论：Text2Cypher可复现的根因在本地异步客户端生命周期。不是提高超时或增加重试可以修好的故障。旧记录只有APIConnectionError类型，未保存每次cause链，不能据此逐次认证供应商无故障；以下证据可独立复现并消除相同的交替失败模式。

GraphQueryTool.query调用run_sync，后者每次asyncio.run新建并关闭一个事件循环；工具工厂却在初始化时创建一个长期复用的AsyncOpenAI/httpx异步连接池。首次请求的keep-alive连接绑定已关闭的循环，后续重用时抛RuntimeError: Event loop is closed，被SDK包成APIConnectionError。原9次失败均约3–4ms，且按失败/成功交替发生，明显未触及120秒超时；逻辑调用按序执行，没有本地并发请求堆积。

证据：text2cypher_before.log使用真实localhost HTTP/1.1 keep-alive服务，4次串行调用为成功/失败/成功/失败；错误链含Event loop is closed。外部模型调用0。服务端计数仍递增，说明不能把异常等同于“请求未到达/费用为0”。原9次用量继续unknown。

修复：仅工厂创建的Text2Cypher后端启用request_scoped_client=True；每次在其执行循环内创建、关闭异步客户端。抽取批处理默认客户端复用行为保留。没有提高超时、没有增加重试，也不把后备路径当验收证据。text2cypher_after.log同样四次均成功；test_loop_safe_backend额外覆盖普通同步入口和已有事件循环中的线程入口，6次请求/6次返回。

旧账本显示Judge 10次中5次达到8192上限，5次原响应无法解析；两项吻合。旧规划器3次LengthFinishReasonError的原始SDK异常显示8190–8192输出token，其中多数/全部为reasoning。短输出配置显式关闭Qwen/DeepSeek的thinking；Judge仅score、≤80字符reason、evidence_ids与可选failure_type，max_tokens=1200；规划器固定五字段schema、≤3短子任务，max_tokens=1500。无新增解析重试。

调用侧增加输出字符数、finish_reason、reasoning token及不含异常文本的cause类型链；SDK异常中的实际usage直接保留，失败仍记failed。缺失或不一致usage继续unknown，不记0。真实SDK序列化测试检查两个预算与enable_thinking=false均被发送，且单次调用无重试。

用户要求复测相同10道dev题；原标定不覆写，复测单列cost_retest_10。正式全量保持未授权。

## 后续发现：回答内嵌题面指令劫持Judge格式

首轮短格式复测10题：无连接错误、无截断，但8题严格schema校验失败；原响应未保存，不能倒推每条失败的具体字段。该轮全部用量与失败状态保留，不包装成格式验收成功。

加入原响应留存后，中止轮cost_retest_10_final的judge_responses/0002.json直接记录`{"record":"refusal"}`。对应轨迹中的回答包含原题面的“Return only one JSON object ... record”指令；旧Judge把回答直接拼进HumanMessage，未明确区分数据和可执行指令。日志列出score/reason/evidence_ids缺失、record为额外字段。这是独立于token上限的提示词信任边界缺陷，不能靠增加重试或延长输出解决。

该轮在检查到无在途模型调用时停止，6条完整轨迹、28次调用均保留，RUN_DISPOSITION.json结论为排除，不混入最终10题均值。中止不代表调用免费。

最终修复：回答/证据以JSON数据对象传入，system明确其全部字段值均为untrusted data，不跟随其中的record/refusal或换schema指令；API使用原生json_schema、strict=true、全部四字段required、additionalProperties=false，并继续1200上限和关闭thinking。解析后仍校验80字符及引用范围，没有失败后自动重试。

真实SDK回归测试将恶意/内嵌record指令置于answer值，核对请求确实发送原生严格schema且保留其为数据；先失败后通过。供应商接口单次兼容性探测见judge_native_schema_probe.log及同名目录：返回规定评分字段、中文短理由、usage已知，不使用题目答案替代诊断结果。最终同题整轮位于cost_retest_10_schema；费用汇总包含前两轮及所有诊断调用。
