import { useEffect, useState } from "react";
import { ApiError, api } from "../api/client";
import { useShowContent, useWrite } from "../api/queries";
import type { ContentDetail } from "../api/types";
import { useReviewer } from "../hooks/useReviewer";
import { Button, ErrorNotice, Input, Notice, TextArea } from "./ui";

interface Draft {
	headline: string;
	body: string;
	/** The piece version the editor was looking at when they started typing. */
	baseVersion: number;
}

// Unsaved text per piece, so following a link does not throw it away. A reload
// would, so the browser is asked to confirm that.
export const unsavedDrafts = new Map<string, Draft>();

window.addEventListener("beforeunload", (event) => {
	if (unsavedDrafts.size > 0) event.preventDefault();
});

export function Editor({
	content,
	onDirtyChange,
}: {
	content: ContentDetail;
	onDirtyChange: (dirty: boolean) => void;
}) {
	// `null` means no unsaved changes: show whatever the server has now. While
	// there is a draft, refetches never touch it.
	const [draft, setDraftState] = useState<Draft | null>(
		() => unsavedDrafts.get(content.id) ?? null,
	);
	const setDraft = (next: Draft | null) => {
		if (next) unsavedDrafts.set(content.id, next);
		else unsavedDrafts.delete(content.id);
		setDraftState(next);
	};
	const [reviewer] = useReviewer();
	const show = useShowContent();
	const current = content.versions[0];
	const text = draft ?? {
		headline: current?.headline ?? "",
		body: current?.body ?? "",
	};
	const editable = content.allowed_actions.includes("edit");

	const save = useWrite(
		(saved: Draft) =>
			api.editText(content.id, {
				// Not `content.version`: that would silently overwrite changes made
				// by others since the editor started typing.
				expected_version: saved.baseVersion,
				headline: saved.headline,
				body: saved.body,
				reviewer: reviewer || undefined,
			}),
		async (updated) => {
			await show(updated);
			setDraft(null);
		},
	);

	const dirty = draft !== null;
	useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange]);

	const change = (field: "headline" | "body", value: string) =>
		setDraft({
			headline: text.headline,
			body: text.body,
			baseVersion: draft?.baseVersion ?? content.version,
			[field]: value,
		});
	const discard = () => {
		setDraft(null);
		save.reset();
	};
	// While our own save is in flight, a newer version is probably that save.
	const outdated =
		draft !== null && !save.isPending && draft.baseVersion !== content.version;
	const conflict = save.error instanceof ApiError && save.error.status === 409;

	return (
		<div className="space-y-3">
			<Input
				label="Headline"
				maxLength={300}
				value={text.headline}
				readOnly={!editable || save.isPending}
				onChange={(event) => change("headline", event.target.value)}
			/>
			<TextArea
				label="Body"
				rows={6}
				maxLength={10000}
				value={text.body}
				readOnly={!editable || save.isPending}
				onChange={(event) => change("body", event.target.value)}
			/>
			{content.review_state === "approved" && (
				<p className="text-gray-500 text-sm">
					Approved text is locked. Reopen it to make changes.
				</p>
			)}
			{outdated && (
				<Notice tone="warning">
					This content was changed by someone else since you started editing.
					Copy anything you want to keep, then discard your changes to load the
					latest text.
				</Notice>
			)}
			<ErrorNotice error={save.error} />
			{draft && (
				<div className="flex gap-2">
					<Button
						variant="primary"
						disabled={
							!editable ||
							save.isPending ||
							!draft.headline.trim() ||
							!draft.body.trim()
						}
						onClick={() => save.mutate(draft)}
					>
						Save
					</Button>
					<Button onClick={discard}>
						{outdated || conflict ? "Discard and load latest" : "Discard"}
					</Button>
				</div>
			)}
		</div>
	);
}
