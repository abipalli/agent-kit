import type { ExtensionAPI } from "@mariozechner/pi-coding-agent";

function summarizeToolCall(toolName: string, input: Record<string, unknown> | undefined): string {
	const name = toolName.replace(/^mcp__[^_]+__/, "");
	if (!input) return `Running ${name}...`;

	if (name === "bash" && typeof input.command === "string") {
		const cmd = input.command.trim().split("\n")[0].slice(0, 48);
		return `Running: ${cmd}${input.command.length > 48 ? "…" : ""}`;
	}
	if ((name === "read" || name === "edit" || name === "write") && typeof input.path === "string") {
		const file = input.path.split("/").slice(-2).join("/");
		const verb = name === "read" ? "Reading" : name === "edit" ? "Editing" : "Writing";
		return `${verb} ${file}`;
	}
	return `Running ${name}...`;
}

export default function (pi: ExtensionAPI) {
	pi.on("tool_call", async (event, ctx) => {
		if (!ctx.hasUI) return;
		ctx.ui.setWorkingMessage(summarizeToolCall(event.toolName, event.input as Record<string, unknown> | undefined));
	});

	pi.on("tool_result", async (_event, ctx) => {
		if (!ctx.hasUI) return;
		ctx.ui.setWorkingMessage("Thinking...");
	});

	pi.on("agent_end", async (_event, ctx) => {
		if (!ctx.hasUI) return;
		ctx.ui.setWorkingMessage();
	});
}
