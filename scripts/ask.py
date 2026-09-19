from __future__ import annotations

import argparse
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from backend.application.research_chat.dto import ResearchChatRequest
from backend.config.containers import Container
from backend.config.settings import AppSettings
from backend.workflows.research.contracts import RetrievedContext


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description='Ask the sodium battery RAG system.')
    parser.add_argument('query', help='User question.')
    parser.add_argument('--mode', choices=['dense', 'bm25', 'hybrid'], default=None, help='Retrieval mode.')
    parser.add_argument('--show-context', action='store_true', help='Print retrieved chunks.')
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = AppSettings(_env_file=PROJECT_ROOT / ".env", project_root=PROJECT_ROOT)  # type: ignore[call-arg]
    workflow = Container(settings).research_workflow
    request = ResearchChatRequest(query=args.query, mode=args.mode)
    state = workflow.invoke_state(request)
    answer = workflow.answer_from_state(state)

    print('\n=== Answer ===')
    print(answer.result.get('answer', ''))
    print('\n=== Trust Report ===')
    trust_report = answer.trust_report
    if trust_report is None:
        print('answer_supported=None')
        print('evidence_overlap=0.0')
        print('unique_sources=0')
        print('No trust report generated.')
    else:
        print(f'answer_supported={trust_report.answer_supported}')
        print(f'evidence_overlap={trust_report.evidence_overlap}')
        print(f'unique_sources={trust_report.unique_sources}')
        print(trust_report.recommendation)

    if args.show_context:
        print('\n=== Context ===')
        retrieved = state.get('retrieved_context')
        if isinstance(retrieved, RetrievedContext):
            context = retrieved
        elif isinstance(retrieved, dict):
            context = RetrievedContext(**retrieved)
        else:
            context = RetrievedContext()
        for i, doc in enumerate(context.documents, start=1):
            source = doc.metadata.get('source_name', 'unknown')
            page = doc.metadata.get('page', 'n/a')
            modality = doc.metadata.get('modality', 'text')
            image_path = doc.metadata.get('image_path')
            print(f'\n[{i}] source={source} page={page} modality={modality}')
            if image_path:
                print(f'image_path={image_path}')
            print(doc.page_content[:800])


if __name__ == '__main__':
    main()
