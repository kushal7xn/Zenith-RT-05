Canonical validated outputs live in FULL_CODE_work/submission/:
- FULL_CODE_work/submission/R5_predictions.csv (39,769 rows)
- FULL_CODE_work/submission/R5_emerging_flags.csv (40 rows, max 2/week)
- FULL_CODE_work/submission/detector_cmd.txt

FULL_CODE_work/output/ holds downstream dashboard/DB artifacts:
- classified_feedback.csv (39,769 rows, 15 columns)
- ai_intelligence_bundle.json (6-engine analytics & briefs bundle)
- weekly_briefs/ (one-page Markdown briefs per region)

Note: If output/R5_emerging_flags.csv (65 rows) still exists on disk, it is an
older locked copy held open by a local viewer/Excel; delete it once closed. It is
NOT used by evaluate.py, check_handoff.py, make_handoff_zip.py, or pipeline.py.
