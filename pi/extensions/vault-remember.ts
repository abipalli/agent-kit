import type { ExtensionAPI } from "@mariozechner/pi-coding-agent";
import { Key } from "@mariozechner/pi-tui";

export default function (pi: ExtensionAPI) {
	pi.registerShortcut(Key.ctrlShift("r"), {
		description: "Prefill 'remember this: ' to save to vault memory",
		handler: async (ctx) => {
			if (!ctx.hasUI) return;
			const current = ctx.ui.getEditorText();
			if (!current.startsWith("remember this")) {
				ctx.ui.setEditorText(current ? `remember this: ${current}` : "remember this: ");
			}
		},
	});
}
