// Spec 211 / F-047: a named but unknown artifact format is refused, never
// silently validated as JSON. The absent-format JSON default is unchanged.
import assert from "node:assert/strict";
import { artifactFormat, validateArtifactContent } from "../src/canvas-chat/artifact-formats.js";

for (const typo of ["yamm", "html", "intent", "JSONX", 42]) {
  const result = validateArtifactContent('{"valid":"json"}', typo);
  assert.equal(result.status, "invalid", `format ${typo} must be refused`);
  assert.equal(result.message, "Unsupported format");
}
// Known IDs are case-insensitive, as artifactFormat() always was.
assert.equal(validateArtifactContent('{"a":1}', "JSON").status, "valid");
assert.equal(validateArtifactContent("a: 1", "YAML").status, "valid");
// Absent format keeps the historical JSON default.
assert.equal(validateArtifactContent('{"a":1}').status, "valid");
assert.equal(validateArtifactContent('{"a":1}', "").status, "valid");
assert.equal(validateArtifactContent("not json", undefined).status, "invalid");
// artifactFormat()'s own normalisation contract (used for display/export) is unchanged.
assert.equal(artifactFormat("missing").id, "json");
console.log("artifact-formats-211: ok");
