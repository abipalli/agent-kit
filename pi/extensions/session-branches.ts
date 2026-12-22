import type { ExtensionAPI, ExtensionCommandContext, ExtensionContext } from "@earendil-works/pi-coding-agent";
import { SessionManager } from "@earendil-works/pi-coding-agent";

// A small menu under the editor for branching sessions and getting back.
//   /branch    fork this session here and continue in the new branch
//   /parent    return to the session this one was branched from
//   /branches  pick from the parent, siblings and child branches
// Ctrl+Alt+B puts "/branches" in the editor. Shortcuts get a plain context,
// which can't switch sessions, so the menu itself runs as a command.

const WIDGET = "session-branches";

function short(path: string | undefined): string {
	if (!path) return "?";
	return path.split("/").pop()!.replace(/\.jsonl$/, "").slice(-8);
}

function label(s: { name?: string; firstMessage: string; path: string }): string {
	const text = (s.name || s.firstMessage || short(s.path)).replace(/\s+/g, " ").trim();
	return text.length > 60 ? `${text.slice(0, 59)}…` : text;
}

async function related(ctx: ExtensionContext) {
	const current = ctx.sessionManager.getSessionFile();
	const parent = ctx.sessionManager.getHeader()?.parentSession;
	const all = await SessionManager.list(ctx.sessionManager.getCwd());
	const children = all.filter((s) => current && s.parentSessionPath === current);
	const siblings = all.filter((s) => parent && s.parentSessionPath === parent && s.path !== current);
	const parentInfo = parent ? all.find((s) => s.path === parent) : undefined;
	return { current, parent, parentInfo, children, siblings };
}

async function render(ctx: ExtensionContext) {
	if (!ctx.hasUI) return;
	const { parent, parentInfo, children } = await related(ctx);
	const t = ctx.ui.theme;
	const parts = [
		t.fg("accent", "⎇ /branch"),
		parent ? t.fg("accent", `↩ /parent`) + t.fg("dim", ` (${parentInfo ? label(parentInfo) : short(parent)})`) : t.fg("dim", "↩ root session"),
		t.fg("accent", "☰ /branches") + t.fg("dim", ` (${children.length} child${children.length === 1 ? "" : "ren"})`),
		t.fg("dim", "ctrl+alt+b"),
	];
	ctx.ui.setWidget(WIDGET, [parts.join(t.fg("dim", "  ·  "))], { placement: "belowEditor" });
}

async function switchTo(ctx: ExtensionCommandContext, path: string) {
	await ctx.waitForIdle();
	const result = await ctx.switchSession(path);
	if (result.cancelled) ctx.ui.notify("Switch cancelled", "warning");
}

export default function (pi: ExtensionAPI) {
	pi.on("session_start", async (_event, ctx) => render(ctx));

	pi.registerCommand("branch", {
		description: "Branch this session here and continue in the new branch",
		handler: async (_args, ctx) => {
			await ctx.waitForIdle();
			const leaf = ctx.sessionManager.getLeafId();
			if (!leaf) return ctx.ui.notify("Nothing to branch from yet", "warning");
			const result = await ctx.fork(leaf, { position: "at" });
			if (result.cancelled) ctx.ui.notify("Branch cancelled", "warning");
		},
	});

	pi.registerCommand("parent", {
		description: "Return to the session this one was branched from",
		handler: async (_args, ctx) => {
			const parent = ctx.sessionManager.getHeader()?.parentSession;
			if (!parent) return ctx.ui.notify("This is a root session", "info");
			await switchTo(ctx, parent);
		},
	});

	pi.registerCommand("branches", {
		description: "Pick the parent, a sibling or a child branch",
		handler: async (_args, ctx) => {
			const { parent, parentInfo, children, siblings } = await related(ctx);
			const options: { title: string; path?: string; action?: "branch" }[] = [
				{ title: "⎇  New branch from here", action: "branch" },
			];
			if (parent) options.push({ title: `↩  Parent: ${parentInfo ? label(parentInfo) : short(parent)}`, path: parent });
			for (const c of children) options.push({ title: `↳  Child: ${label(c)}`, path: c.path });
			for (const s of siblings) options.push({ title: `↔  Sibling: ${label(s)}`, path: s.path });

			const choice = await ctx.ui.select("Session branches", options.map((o) => o.title));
			const picked = options.find((o) => o.title === choice);
			if (!picked) return;
			if (picked.action === "branch") {
				await ctx.waitForIdle();
				const leaf = ctx.sessionManager.getLeafId();
				if (leaf) await ctx.fork(leaf, { position: "at" });
				return;
			}
			if (picked.path) await switchTo(ctx, picked.path);
		},
	});

	pi.registerShortcut("ctrl+alt+b", {
		description: "Open the session branches menu",
		handler: async (ctx) => {
			if (ctx.hasUI) ctx.ui.setEditorText("/branches");
		},
	});
}
