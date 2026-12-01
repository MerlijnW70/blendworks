const ASSIGNMENT = /^([A-Za-z_]\w*)\s*(?::[^=\n]*)?=(?!=)\s*([\s\S]*)$/;
const CHAIN = /[A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*)*/y;
const OPEN = "([{";
const CLOSE = ")]}";

const CONTAINERS = new Set(["dict", "list", "tuple", "set", "frozenset", "isinstance", "issubclass", "len", "type", "repr", "str", "print", "hasattr", "namedtuple", "command"]);
const STORING_METHODS = /\.(?:add|provide|register)$/;

export const COMPUTED_NAMES = /\b(?:globals|vars|getattr|eval|exec|locals)\s*\(/;

export function assignmentOf(statement: string): [string, string] | undefined {
  const match = ASSIGNMENT.exec(statement.trim());
  return match === null ? undefined : [match[1] as string, match[2] as string];
}

export function dropLambdas(code: string): string {
  let out = "";
  let at = 0;
  while (at < code.length) {
    const found = /\blambda\b/g;
    found.lastIndex = at;
    const match = found.exec(code);
    if (match === null) break;
    out += code.slice(at, match.index);
    let depth = 0;
    let end = code.indexOf(":", match.index);
    if (end < 0) end = code.length;
    for (; end < code.length; end += 1) {
      const char = code[end] as string;
      if (OPEN.includes(char)) depth += 1;
      else if (CLOSE.includes(char)) {
        if (depth === 0) break;
        depth -= 1;
      } else if ((char === "," || char === "\n") && depth === 0) break;
    }
    out += "None";
    at = end;
  }
  return out + code.slice(at);
}

function previous(code: string, at: number): string {
  for (let index = at - 1; index >= 0; index -= 1) if (!/\s/.test(code[index] as string)) return code[index] as string;
  return "";
}

function next(code: string, at: number): string {
  for (let index = at; index < code.length; index += 1) if (!/\s/.test(code[index] as string)) return code[index] as string;
  return "";
}

export function executedReferences(code: string): string[] {
  const out: string[] = [];
  const stack: boolean[] = [];
  let lastChain = "";
  let lastEnd = -1;
  let at = 0;
  while (at < code.length) {
    const char = code[at] as string;
    if (OPEN.includes(char)) {
      const before = previous(code, at);
      const callee = code.slice(lastEnd, at).trim() === "" ? lastChain : "";
      stack.push(char === "(" && /[\w)\]]/.test(before) && !CONTAINERS.has(callee) && !STORING_METHODS.test(callee));
      at += 1;
      continue;
    }
    if (CLOSE.includes(char)) {
      stack.pop();
      at += 1;
      continue;
    }
    CHAIN.lastIndex = at;
    const chain = /[A-Za-z_]/.test(char) && (at === 0 || !/\w/.test(code[at - 1] as string)) ? CHAIN.exec(code) : null;
    if (chain === null) {
      at += 1;
      continue;
    }
    const after = next(code, at + chain[0].length);
    if (after === "(" || after === "[" || stack[stack.length - 1] === true || previous(code, at) === "@") out.push(chain[0].replace(/\s+/g, ""));
    lastChain = chain[0].replace(/s+/g, "");
    lastEnd = at + chain[0].length;
    at += chain[0].length;
  }
  return out;
}
