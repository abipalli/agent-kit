import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// Registers every model a LiteLLM proxy exposes as the `litellm` provider.
// Base URL: LITELLM_BASE_URL, else the first line of ~/.config/litellm/base-url (e.g. https://llm.example.com/v1).
// Key: the file in LITELLM_KEY_FILE, else ~/.config/litellm/pi.key or ~/.config/litellm/pi-laptop.key (one key per
// client), else LITELLM_API_KEY. The files matter when pi is launched without a shell profile (e.g. by Orca).
// For a private CA, start pi with NODE_EXTRA_CA_CERTS set.
const DEFAULT_CONTEXT = 128_000;
const DEFAULT_MAX_OUT = 16_384;

type ModelInfo = {
	model_name: string;
	model_info?: {
		max_input_tokens?: number | null;
		max_output_tokens?: number | null;
		supports_reasoning?: boolean | null;
		supports_vision?: boolean | null;
		mode?: string | null;
	};
};

const expand = (p: string) => p.replace(/^~(?=\/)/, homedir());

function keySource(): { value?: string; config: string } {
	const candidates = process.env.LITELLM_KEY_FILE
		? [process.env.LITELLM_KEY_FILE]
		: ["~/.config/litellm/pi.key", "~/.config/litellm/pi-laptop.key"];
	for (const c of candidates) {
		const file = expand(c);
		if (existsSync(file)) return { value: readFileSync(file, "utf8").trim(), config: `!cat ${file}` };
	}
	return { value: process.env.LITELLM_API_KEY, config: "$LITELLM_API_KEY" };
}

function baseUrl(): string | undefined {
	const env = process.env.LITELLM_BASE_URL;
	if (env) return env.replace(/\/$/, "");
	const file = expand("~/.config/litellm/base-url");
	if (existsSync(file)) return readFileSync(file, "utf8").split("\n")[0].trim().replace(/\/$/, "") || undefined;
	return undefined;
}

export default async function (pi: ExtensionAPI) {
	const url = baseUrl();
	const key = keySource();
	const apiKey = key.value;
	if (!url || !apiKey) return;

	let entries: ModelInfo[];
	try {
		const res = await fetch(`${url}/model/info`, {
			headers: { Authorization: `Bearer ${apiKey}` },
			signal: AbortSignal.timeout(5000),
		});
		if (!res.ok) {
			console.warn(`[litellm-models] ${url}/model/info returned ${res.status}`);
			return;
		}
		entries = ((await res.json()) as { data?: ModelInfo[] }).data ?? [];
	} catch (err) {
		console.warn(`[litellm-models] could not reach ${url}: ${err instanceof Error ? err.message : err}`);
		return;
	}

	// One entry per alias; a router alias can list several deployments.
	const byName = new Map<string, ModelInfo>();
	for (const e of entries) {
		if (e.model_info?.mode && e.model_info.mode !== "chat") continue; // skip embeddings etc.
		if (!byName.has(e.model_name)) byName.set(e.model_name, e);
	}
	if (byName.size === 0) return;

	pi.registerProvider("litellm", {
		baseUrl: url,
		api: "openai-completions",
		apiKey: key.config,
		models: [...byName.values()]
			.sort((a, b) => a.model_name.localeCompare(b.model_name))
			.map(({ model_name: id, model_info: mi = {} }) => ({
				id,
				name: id,
				reasoning: mi.supports_reasoning === true,
				input: mi.supports_vision ? ["text", "image"] : ["text"],
				contextWindow: mi.max_input_tokens || DEFAULT_CONTEXT,
				maxTokens: mi.max_output_tokens || DEFAULT_MAX_OUT,
				cost: { input: 0, output: 0, cacheRead: 0, cacheWrite: 0 },
			})),
	});
}
