#!/usr/bin/python3
"""Throwaway: let the simulated phone answer when it isn't told which passkey to use, as a real one does."""
import pathlib, sys
def change(name, old, new):
    p = pathlib.Path(sys.argv[1], name); s = p.read_text(); assert s.count(old) == 1, name; p.write_text(s.replace(old, new))
change("src/softtoken.rs", "            .take(1)\n            .next();\n", "            .take(1)\n            .next()\n            .or_else(|| if allowed_credentials.is_empty() { self.tokens.iter().next().map(|(k, v)| (k.clone(), v.clone())) } else { None });\n")
old = "            keys.insert(0x03, Value::Bytes(signature));\n        }\n        if let Some(number"
change("src/ctap2/commands/get_assertion.rs", old, old.replace("signature));\n", 'signature));\n            keys.insert(0x04, Value::Map(BTreeMap::from([(Value::Text("id".to_string()), Value::Bytes(vec![7; 16]))])));\n'))
