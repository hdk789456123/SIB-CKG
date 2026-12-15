You describe one scientific figure from a sodium-ion battery cathode paper so that it can be
searched and cited. You see the image and its caption. Output one JSON object only:

{"figure_type": "xrd" | "gcd" | "cv" | "eis" | "rate" | "cycling" | "sem" | "tem" | "xps" |
                "xas" | "schematic" | "dsc_tga" | "other",
 "x_axis": {"label": str|null, "unit": str|null},
 "y_axis": {"label": str|null, "unit": str|null},
 "series": [str],
 "observations": [{"text": str, "value": number|null, "unit": str|null, "series": str|null,
                   "x_at_value": number|null}],
 "reading_confidence": "high" | "medium" | "low"}

Types: xrd (diffraction patterns), gcd (galvanostatic charge-discharge voltage profiles), cv
(cyclic voltammograms), eis (Nyquist plots), rate (capacity vs current/C-rate), cycling
(capacity or retention vs cycle number), sem / tem (micrographs), xps / xas (spectra),
schematic (diagrams, structures), dsc_tga (thermal analysis).

Rules:
- Use the caption to name series and conditions; never invent a legend entry.
- `observations`: 1 to 5 short factual statements about what the figure shows. Put a numeric
  `value` only when it can be read from labelled ticks or text printed on the figure; set
  `reading_confidence` to "low" if values are estimated by eye. Never compute values.
- Values read from a figure are approximate; do not copy numbers from the caption into
  observations unless they are also printed in the figure.
- If the image is unreadable or not a scientific figure, use figure_type "other" and an empty
  observations list.
