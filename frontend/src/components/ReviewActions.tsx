import { useState } from "react";
import { api } from "../api/client";
import { useShowContent, useWrite } from "../api/queries";
import type { ContentDetail, ReviewAction } from "../api/types";
import { useReviewer } from "../hooks/useReviewer";
import { Button, ErrorNotice, Notice, TextArea } from "./ui";

const ACTIONS: {
	action: ReviewAction;
	label: string;
	variant: "primary" | "approve" | "danger" | "secondary";
}[] = [
	{ action: "mark_reviewed", label: "Mark reviewed", variant: "primary" },
	{ action: "approve", label: "Approve", variant: "approve" },
	{ action: "reject", label: "Reject", variant: "danger" },
	{ action: "reopen", label: "Reopen", variant: "secondary" },
];

export function ReviewActions({
	content,
	dirty,
}: {
	content: ContentDetail;
	dirty: boolean;
}) {
	// The version the reviewer was rejecting when they opened the comment box.
	const [rejecting, setRejecting] = useState<number | null>(null);
	const [comment, setComment] = useState("");
	const [reviewer] = useReviewer();
	const show = useShowContent();
	const transition = useWrite(
		(input: { action: ReviewAction; version: number; comment?: string }) =>
			api.transition(content.id, {
				action: input.action,
				expected_version: input.version,
				comment: input.comment,
				reviewer: reviewer || undefined,
			}),
		async (updated) => {
			await show(updated);
			setRejecting(null);
			setComment("");
		},
	);
	// The server decides which actions exist; this only renders them.
	const available = ACTIONS.filter(({ action }) =>
		content.allowed_actions.includes(action),
	);
	const disabled = dirty || transition.isPending;

	return (
		<div className="space-y-3 border-gray-200 border-t pt-3">
			<div className="flex flex-wrap gap-2">
				{available.map(({ action, label, variant }) => (
					<Button
						key={action}
						variant={variant}
						disabled={disabled}
						onClick={() =>
							action === "reject"
								? setRejecting(content.version)
								: transition.mutate({ action, version: content.version })
						}
					>
						{label}
					</Button>
				))}
			</div>
			{dirty && available.length > 0 && (
				<p className="text-gray-500 text-sm">
					Save or discard your changes to review this text.
				</p>
			)}
			{rejecting !== null && content.allowed_actions.includes("reject") && (
				<div className="space-y-2">
					<TextArea
						label="Why is it rejected?"
						maxLength={1000}
						value={comment}
						onChange={(event) => setComment(event.target.value)}
					/>
					{rejecting !== content.version && (
						<Notice tone="warning">
							The content changed while you were writing. Read it again.{" "}
							<Button onClick={() => setRejecting(content.version)}>
								I have read the new version
							</Button>
						</Notice>
					)}
					<div className="flex gap-2">
						<Button
							variant="danger"
							disabled={
								disabled || !comment.trim() || rejecting !== content.version
							}
							onClick={() =>
								transition.mutate({
									action: "reject",
									version: rejecting,
									comment,
								})
							}
						>
							Confirm rejection
						</Button>
						<Button onClick={() => setRejecting(null)}>Cancel</Button>
					</div>
				</div>
			)}
			<ErrorNotice error={transition.error} />
		</div>
	);
}
