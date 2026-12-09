# Words a hand-written MCP tool already said on main

`tests/tool-list.test.ts` holds every word of `lib/tool-list.json` to the product's banned terms (`lib/studio-copy.ts`, ADR-0091). The MCP
server's hand-written tools were held only to their own rule (`mcp-server/tests/test_server.py`), and some say a banned term today ("engine",
".toml"). Slice 1 (ADR-0183) changes no word a model reads, so those terms are allowed where they already stand, one file per group
(`<group>.json`: `{"<where>": ["<term label>", ...]}`, where is the test's own name for the place, such as `wing.read_wing` or
`wing.read_wing.wing`). A term in a place not listed fails; the files shrink as the tools are generated.
