# Řidičák volně development instructions

- Use Czech for application copy and English for technical documentation, source identifiers and commits.
- Start with group B. Keep group applicability and versioned rules in the domain model. Use only approved releases in the application.
- The marked testing branch can use the documented text-only subset reconciled against the official practice lesson and bulletin. Keep that scope visibly distinct from a complete exam release.
- Preserve exact question wording, option order, source identities and media associations. An answer must have explicit official evidence. Stop an import on incomplete traversal, conflicting evidence or unrecognized markup.
- Keep source snapshots, candidate datasets, test fixtures and approved releases distinct. Keep raw source data, candidate files and multimedia out of Git unless review has confirmed the applicable rights.
- Keep the data pipeline independent of the UI. Keep browser persistence and exam behavior independent of presentation.
- Preserve absolute exam deadlines and dataset versions across tabs and reloads. Practice may give immediate feedback. An active exam displays feedback only after finalization.
- Validate and test repository changes before review. Run `python -m unittest discover -s pipeline/tests -v` for the pipeline and use the commands in README for later milestones.
- Use small focused commits and development branches. Dataset changes need a documented independent check and explicit maintainer approval. Public deployment additionally needs a complete release review and maintainer approval.
- Never put credentials, user progress or candidate source snapshots in Git logs, public artifacts or issues. Fetch only documented public endpoints at conservative rates. Treat access challenges as a stop.
