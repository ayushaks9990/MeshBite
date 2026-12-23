# Fix a Render Blueprint rejected after a Git merge

A marker beginning with seven less-than signs and the word HEAD in a committed file means Git saved two competing versions. Render cannot parse those lines as YAML. Removing only the separators can leave both versions active.

## Windows

1. Extract this ZIP into a **new folder**. Leave the current Git checkout unchanged.
2. Open the extracted folder containing this file and `render.yaml` in File Explorer. Type `powershell` in the address bar and press Enter.
3. With Python 3.9+ and Git installed, run the following command.

~~~powershell
py .\scripts\repair.py
~~~

If your Python executable is named `python`, use `python .\scripts\repair.py` instead.

4. Paste the GitHub repository URL linked to the Render Blueprint. Enter the connected branch. Accept the default only if it is `main`.
5. The script creates a new sibling folder and inspects the branch's tracked files. Review the listed changes. It replaces each marked file **in full** with its clean release copy. Unmarked files stay unchanged. Your previous commit retains the original versions. If you customized a marked file, inspect the staged diff in another terminal before deciding whether to keep the replacement.
6. Type `PUSH` only if the repo, branch and file replacements are correct. Pressing Enter leaves the repair staged locally. The script uses a normal push without rewriting history. If Git refuses the push, resolve the authentication or branch protection message. Do not force-push.
7. Open the new Render sync and check that the commit ID matches the one printed. An earlier failed sync keeps its old error. Once the new deploy succeeds, visit the Docker Web Service at `/health` and then `/`.

This procedure repairs markers that already reached GitHub. If a merge is still in progress only on your computer, the fresh clone will not contain those local files. Keep your original copy for any unpushed edits. When no markers are found, check the exact branch, commit and Blueprint path in Render.

## Prevention

Run `python scripts/repair.py --check` from a Git checkout after staging and before committing. It checks staged files, including YAML, Python, TSX, JavaScript, JSON and documentation. A nonzero exit indicates remaining conflict markers or unresolved Git entries. The release workflow runs the same check on GitHub. The repair script does not add itself or the workflow to an existing remote unless the corresponding file is itself conflicted.
