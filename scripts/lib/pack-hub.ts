export const COMMAND_MODULE = /^bridge\/blendworks_bridge\/(core|packs\/[^/]+)\/commands\/[^/]+\.py$/;
export const HUB = "bridge/blendworks_bridge/core/commands/__init__.py";
const MANIFEST = /^(bridge\/blendworks_bridge\/packs\/[^/]+)\/pack\.toml$/;
const REGISTERED = /^(?:limits|hooks)\s*=\s*\[([^\]]*)\]/gm;

export function registeredModules(index: { fileSet: Set<string> }, read: (file: string) => string | undefined): string[] {
  return [...index.fileSet].flatMap((file) => {
    const folder = MANIFEST.exec(file)?.[1];
    if (folder === undefined) return [];
    return [...(read(file) ?? "").matchAll(REGISTERED)].flatMap((match) => [...(match[1] ?? "").matchAll(/"([^"]+)"/g)].map((name) => name[1] ?? "").map((name) => `${folder}/${name}.py`));
  }).filter((file) => index.fileSet.has(file));
}

export function hubModules(index: { fileSet: Set<string> }, read: (file: string) => string | undefined = () => undefined): string[] {
  return [...new Set([...[...index.fileSet].filter((file) => COMMAND_MODULE.test(file) && file !== HUB), ...registeredModules(index, read)])].sort();
}
