# Siri Astra for Surge

Surge loads [the reviewed bundle](https://raw.githubusercontent.com/ab00b/proxy-rules/main/siri-llm/dist/siri-astra.js) from main. Keep the OpenAI key in the private Surge script argument. Never commit a profile or send the key to CI. Only Siri chat is handled. Writing Tools and Visual Intelligence pass through.

GitHub-hosted runners check [BabyBackup/siri-llm](https://github.com/githubdulong/Script/tree/master/BabyBackup/siri-llm) daily at 20:17 UTC (04:17 Taipei, subject to queue delays). Use **Actions → Siri Astra → Run workflow** on main to check immediately. The snapshot contains source, package metadata, licenses and the upstream commit. Build tooling and dependencies are independently pinned here.

The read-only job rebuilds the script and runs mocked Surge requests. A separate job proposes a draft PR for each new revision, without running the candidate. Closing a PR skips that revision. If a patch or dependency check fails, inspect the failed run and adapt the integration manually. The last merged version stays live.

Review source changes, outbound destinations, credential use, logs, licensing and the generated diff before merging. GitHub may suppress new workflow runs for bot-created PRs, so inspect the linked build. Merge publishes to the URL above. Each device refreshes on its own schedule. Verify a real Siri request and the model and search metadata in Surge's local SiriAstra.Last record. Revert the merge to restore a previous bundle, then refresh the script on each device.

From this directory, use Node 24 and Python 3. Run `npm ci --ignore-scripts`, optionally `python3 scripts/update.py`, then `npm run build && npm test`. Keep edits in patches and scripts. The upstream snapshot is replaced on update.

Original source © 2026 baby (Yu9191), [MIT](upstream/LICENSE). This adaptation changes the provider, search, citation handling, outbound request restrictions and diagnostics. See [third-party notices](upstream/NOTICE).
