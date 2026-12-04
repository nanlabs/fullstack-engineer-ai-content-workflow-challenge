import type { ContentDetail, ReviewEvent, Version } from "../api/types";
import { formatTime, STATE_LABELS } from "../labels";
import { Card } from "./ui";

const ORIGINS: Record<Version["origin"], string> = {
	human: "Written by a person",
	ai_generation: "AI draft",
	ai_translation: "AI translation",
};

const ACTIONS: Record<ReviewEvent["action"], string> = {
	ai_result: "AI suggested",
	edit: "Edited",
	mark_reviewed: "Marked reviewed",
	approve: "Approved",
	reject: "Rejected",
	reopen: "Reopened",
};

export function History({ content }: { content: ContentDetail }) {
	if (!content.versions.length && !content.generations.length) return null;
	return (
		<Card title="History">
			<Section title={`Versions (${content.versions.length})`}>
				{content.versions.map((version) => (
					<li key={version.id}>
						<details>
							<summary className="cursor-pointer">
								v{version.number} · {ORIGINS[version.origin]} ·{" "}
								{formatTime(version.created_at)}
							</summary>
							<p className="mt-1 font-medium">{version.headline}</p>
							<p className="whitespace-pre-wrap">{version.body}</p>
						</details>
					</li>
				))}
			</Section>
			<Section title={`Review trail (${content.review_events.length})`}>
				{content.review_events.map((event) => (
					<li key={event.id}>
						{ACTIONS[event.action]}
						{event.reviewer && ` by ${event.reviewer}`} →{" "}
						{STATE_LABELS[event.to_state]} · {formatTime(event.created_at)}
						{event.comment && <em> “{event.comment}”</em>}
					</li>
				))}
			</Section>
			<Section title={`AI runs (${content.generations.length})`}>
				{content.generations.map((run) => (
					<li key={run.id}>
						{run.kind} · {run.status}
						{run.error_code && ` (${run.error_code})`} · {run.provider}/
						{run.model}
						{run.input_tokens !== null &&
							` · ${run.input_tokens} in, ${run.output_tokens} out tokens · ${run.latency_ms} ms`}
					</li>
				))}
			</Section>
		</Card>
	);
}

function Section({
	title,
	children,
}: {
	title: string;
	children: React.ReactNode;
}) {
	return (
		<details>
			<summary className="cursor-pointer font-medium text-sm">{title}</summary>
			<ul className="mt-2 space-y-2 pl-4 text-gray-700 text-sm">{children}</ul>
		</details>
	);
}
