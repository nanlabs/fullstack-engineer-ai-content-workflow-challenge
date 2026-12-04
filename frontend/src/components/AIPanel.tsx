import { useState } from "react";
import { api, type NewGeneration } from "../api/client";
import { useWrite } from "../api/queries";
import type { ContentDetail } from "../api/types";
import { ProviderSelect } from "./ProviderSelect";
import { Button, Card, ErrorNotice, TextArea } from "./ui";

/** Drafting: a new AI text for an original, or re-translating a translation. */
export function AIPanel({
	content,
	dirty,
}: {
	content: ContentDetail;
	dirty: boolean;
}) {
	const rejection =
		content.review_state === "rejected"
			? (content.review_events.find((event) => event.action === "reject")
					?.comment ?? "")
			: "";
	// Typed instructions belong to the text they were written about: they survive
	// a failed run and are dropped once a new version arrives.
	const about = content.versions[0]?.id;
	const [typed, setTyped] = useState<{ text: string; about?: string }>();
	const instructions = typed && typed.about === about ? typed.text : rejection;
	const [provider, setProvider] = useState("");
	const source = content.source;
	const run = useWrite(
		({ pieceId, ...data }: NewGeneration & { pieceId: string }) =>
			api.generate(pieceId, data),
	);

	const canGenerate = content.allowed_actions.includes("generate");
	// A translation is rewritten from its original, so the request goes there.
	const canRetranslate =
		source !== null && content.allowed_actions.includes("retranslate");
	if (!canGenerate && !canRetranslate) return null;

	function start() {
		if (
			content.review_state === "reviewed" &&
			!window.confirm("Replace the reviewed text with a new AI version?")
		)
			return;
		const shared = {
			instructions: instructions || undefined,
			provider: provider || undefined,
		};
		run.mutate(
			source
				? {
						...shared,
						pieceId: source.piece_id,
						kind: "translate",
						expected_version: source.version,
						target_locale: content.locale,
						expected_target_version: content.version,
					}
				: {
						...shared,
						pieceId: content.id,
						kind: "generate",
						expected_version: content.version,
					},
		);
	}

	const label = source
		? "Translate again"
		: content.versions.length
			? "Regenerate"
			: "Generate draft";

	return (
		<Card title="AI draft">
			<TextArea
				label={
					rejection
						? "Feedback for the next attempt"
						: "Instructions (optional)"
				}
				maxLength={1000}
				value={instructions}
				onChange={(event) => setTyped({ text: event.target.value, about })}
			/>
			<ProviderSelect value={provider} onChange={setProvider} />
			<ErrorNotice error={run.error} />
			<Button
				variant="primary"
				disabled={dirty || run.isPending}
				onClick={start}
			>
				{label}
			</Button>
		</Card>
	);
}
