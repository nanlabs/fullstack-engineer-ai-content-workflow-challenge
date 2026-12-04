import { api } from "../api/client";
import { useWrite } from "../api/queries";
import type { ContentDetail } from "../api/types";
import { Badge, Button, Card, ErrorNotice, Notice } from "./ui";

/** What the AI extracted from, and explains about, the current text. */
export function Insights({ content }: { content: ContentDetail }) {
	const current = content.versions[0];
	const analyze = useWrite(() =>
		api.generate(content.id, {
			kind: "analyze",
			expected_version: content.version,
		}),
	);
	if (!current) return null;
	const lastRun = content.generations.find(
		(run) => run.kind === "analyze" && run.target_version_id === current.id,
	);
	const { analysis, localization } = current;

	return (
		<Card title="Insights">
			{analysis ? (
				<div className="space-y-2 text-sm">
					<p>
						<strong>Tone:</strong> {analysis.tone} · <strong>Sentiment:</strong>{" "}
						{analysis.sentiment}
					</p>
					<div className="flex flex-wrap gap-1">
						{analysis.keywords.map((keyword) => (
							<Badge key={keyword}>{keyword}</Badge>
						))}
					</div>
				</div>
			) : lastRun?.status === "running" ? (
				<p className="text-gray-500 text-sm">Analyzing…</p>
			) : (
				<p className="text-gray-500 text-sm">This version is not analyzed.</p>
			)}
			{lastRun?.status === "failed" && (
				<Notice tone="error">Analysis failed: {lastRun.error_message}</Notice>
			)}
			{localization && (
				<div className="space-y-2 border-gray-200 border-t pt-3 text-sm">
					<p className="font-medium">Back-translation</p>
					<p className="whitespace-pre-wrap">{localization.back_translation}</p>
					{localization.notes.length > 0 && (
						<>
							<p className="font-medium">Localization notes</p>
							<ul className="list-disc pl-5">
								{localization.notes.map((note) => (
									<li key={note}>{note}</li>
								))}
							</ul>
						</>
					)}
				</div>
			)}
			<ErrorNotice error={analyze.error} />
			{content.allowed_actions.includes("analyze") && (
				<Button disabled={analyze.isPending} onClick={() => analyze.mutate()}>
					{analysis ? "Analyze again" : "Analyze"}
				</Button>
			)}
		</Card>
	);
}
