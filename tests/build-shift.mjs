import {stripTypeScriptTypes} from "node:module";
import {readFileSync,writeFileSync} from "node:fs";
const source=new URL("../static/shift.ts",import.meta.url);
const target=new URL("../static/shift.js",import.meta.url);
const js=stripTypeScriptTypes(readFileSync(source,"utf8")).split("\n").map(l=>l.trimEnd()).join("\n");
if(process.argv.includes("--check")){
  if(js!==readFileSync(target,"utf8"))throw Error("Rebuild shift.js with node tests/build-shift.mjs");
}else writeFileSync(target,js);
