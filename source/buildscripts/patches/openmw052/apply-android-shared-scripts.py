#!/usr/bin/env python3
"""OpenMW-Android 0.52.0: all actors share the code of a Lua script.

Every actor loaded its own copy of the bytecode of each of its scripts. LuaJIT
counts and compiles per copy, so in a town it recorded the same functions again
and again and never came to an end. A script is now compiled once as the body of
a function, and every sandbox gets a new closure of it. The environment and all
local variables of a script belong to the closure, so scripts see as little of
each other as before.
"""
from pathlib import Path
import sys

if len(sys.argv) != 2:
    raise SystemExit("usage: apply-android-shared-scripts.py <openmw-source-dir>")

MARKER = "OPENMW_ANDROID_052_SHARED_SCRIPTS"
EDITS = {
    "components/lua/luastate.hpp": [
        ("""        std::map<VFS::Path::Normalized, sol::bytecode> mCompiledScripts;
""", """        // OPENMW_ANDROID_052_SHARED_SCRIPTS: each call returns a new closure of the script's main function
        std::map<VFS::Path::Normalized, sol::protected_function> mCompiledScripts;
"""),
    ],
    "components/lua/luastate.cpp": [
        ("""        auto iter = mCompiledScripts.find(path);
        if (iter != mCompiledScripts.end())
        {
            sol::load_result res = mSol.load(iter->second.as_string_view(), path.value(), sol::load_mode::binary);
            // Unless we have memory corruption issues, the bytecode is valid at this point, but loading might still
            // fail because we've hit our Lua memory cap
            if (!res.valid())
                throw std::runtime_error("Lua error: " + res.get<std::string>());
            return res;
        }
        sol::function res = loadFromVFS(path);
        mCompiledScripts[path] = res.dump();
        return res;
""", r"""        // OPENMW_ANDROID_052_SHARED_SCRIPTS
        auto iter = mCompiledScripts.find(path);
        if (iter == mCompiledScripts.end())
        {
            // Finds syntax errors that the function around the script would hide.
            loadFromVFS(path);

            std::string source(std::istreambuf_iterator<char>(*mVFS->get(path)), {});
            // Lua accepts a byte order mark and a first line with # only at the beginning of a file.
            if (source.starts_with("\xef\xbb\xbf"))
                source.erase(0, 3);
            if (source.starts_with('#'))
                source.insert(0, "--");
            // No line break before the script, so that errors keep their line numbers.
            sol::load_result res
                = mSol.load("return function(...) " + source + "\nend", path.value(), sol::load_mode::text);
            if (!res.valid())
                throw std::runtime_error(std::string("Lua error: ") += res.get<sol::error>().what());
            iter = mCompiledScripts.emplace(path, res.get<sol::protected_function>()).first;
        }
        return call(iter->second).get<sol::function>();
"""),
    ],
}

root = Path(sys.argv[1])
results = {}
applied = 0
for name, edits in EDITS.items():
    path = root / name
    if not path.is_file():
        raise SystemExit(f"missing expected OpenMW 0.52 source file: {path}")
    raw = path.read_bytes().decode("utf-8")
    text = raw.replace("\r\n", "\n")
    if MARKER in text:
        applied += 1
        continue
    for old, new in edits:
        if text.count(old) != 1:
            raise SystemExit(f"{name}: expected exactly one anchor, found {text.count(old)}: {old[:60]!r}")
        text = text.replace(old, new, 1)
    if MARKER not in text:
        raise SystemExit(f"{name}: marker missing after the edit")
    results[path] = text.replace("\n", "\r\n") if "\r\n" in raw else text

if applied and results:
    raise SystemExit("Shared scripts: only partly applied, restore the OpenMW 0.52 source first")
for path, text in results.items():
    path.write_bytes(text.encode("utf-8"))
print("Shared scripts: " + ("applied" if results else "already applied"))
