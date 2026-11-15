#### Fork changes
- Fixed `parse_qs()` silently dropping every parameter with an empty value (`?token=&id=1` lost `token`)
- Fixed requests having no timeout, so one unresponsive archive.org request hung forever
- Fixed one domain that the archive refused to answer (`-l domains.txt`) killing the whole run via `sys.exit()` instead of just being skipped
- Added `-T/--timeout`
- Output is now written in sorted order, so two runs over the same input produce the same file
- Fixed an invalid escape sequence warning in the banner string
- Added a pytest suite and GitHub Actions CI
- Added `requirements.txt`

#### upstream
See [devanshbatham/ParamSpider](https://github.com/devanshbatham/ParamSpider) for the original project's history.
