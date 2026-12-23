import { existsSync, readFileSync } from "node:fs";
import { homedir } from "node:os";
import type { ExtensionAPI } from "@earendil-works/pi-coding-agent";

// Registers every model a LiteLLM proxy exposes as the `litellm` provider.
// Needs LITELLM_BASE_URL (e.g. https://llm.example.com/v1) and a key: the file in LITELLM_KEY_FILE
// (default ~/.config/litellm/pi-laptop.key, one key per client) if it exists, else LITELLM_API_KEY.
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

function keySource(): { value?: string; config: string } {
	const file = (process.env.LITELLM_KEY_FILE || "~/.config/litellm/pi-laptop.key").replace(/^~(?=\/)/, homedir());
	if (existsSync(file)) return { value: readFileSync(file, "utf8").trim(), config: `!cat ${file}` };
	return { value: process.env.LITELLM_API_KEY, config: "$LITELLM_API_KEY" };
}

export default async function (pi: ExtensionAPI) {
	const baseUrl = process.env.LITELLM_BASE_URL?.replace(/\/$/, "");
	const key = keySource();
	const apiKey = key.value;
	if (!baseUrl || !apiKey) return;

	let entries: ModelInfo[];
	try {
		const res = await fetch(`${baseUrl}/model/info`, {
			headers: { Authorization: `Bearer ${apiKey}` },
			signal: AbortSignal.timeout(5000),
		});
		if (!res.ok) {
			console.warn(`[litellm-models] ${baseUrl}/model/info returned ${res.status}`);
			return;
		}
		entries = ((await res.json()) as { data?: ModelInfo[] }).data ?? [];
	} catch (err) {
		console.warn(`[litellm-models] could not reach ${baseUrl}: ${err instanceof Error ? err.message : err}`);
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
		baseUrl,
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
