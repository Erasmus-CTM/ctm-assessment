# Official complete asset candidate

This separate inspection lane freezes the reviewed composer, board producer
and canonical library source by exact commit. It regenerates Python, core npm
and board partial candidates from their committed official archive metadata,
plus the private scanner index from the independently reviewed strict v2
release-availability report.

The first run calls no complete composer. It verifies canonical partial JSON,
rederives each inventory through the canonical materializer, and emits only a
bounded summary of digests, scopes, versions and provenance. These candidate
digests require independent review.

After that review, a committed reviewed-digest record can enable the script's
`--reviewed-digests` mode. All actual candidates must exactly match that
record. Only then does the canonical `compose_asset_lock` API combine raw
selections and derive the complete inventory. Canonical build, verification
and carried installation check actual bytes with network calls forbidden.

Download `prebuilt-offline-assets` from the [workflow run page](https://github.com/Erasmus-CTM/ctm-assessment/actions/workflows/assets-complete-candidate.yml).
It contains the verified `inspection/complete-built/` asset folder,
`inspection/complete-lock.json` and the `assets-imports.json` scanner sidecar.
The lock and index are build metadata outside the asset folder; keep them
outside `_ctm-assets` and generated sites. Discovery partials and availability
data stay in the runner. This workflow performs no course installation and
does not establish runtime/fork or full offline course/browser acceptance.

The frozen board producer for JSXGraph 1.14.4 is `93b6af8`. A board update
must include the exact producer commit, archive metadata and board digest. Both
`integration/assets-complete-reviewed-digests.json` and
`integration/p13-assets-reviewed-digests.json` must identify the same selections.
The Python, core npm and import-index digests retain the independent review
from discovery jobs 119872057770 and 119871890521 at inspector source
`82747c86`. A changed source or input digest requires a new independent review.

For a board update, the optional lock comparison in `assets-board-inspection.yml`
rebuilds the previous vendor lock from pinned sources, verifies both complete
SHA-256 values and compares the inventories. Only the JSXGraph distribution,
manifest and notices should change. Review the full diff before merging the
new receipts. The workflow never updates them.
