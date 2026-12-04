import { useState } from "react";
import { Link } from "react-router";
import { useContent } from "../api/queries";
import type { ContentDetail } from "../api/types";
import { AIPanel } from "../components/AIPanel";
import { Editor } from "../components/Editor";
import { History } from "../components/History";
import { Insights } from "../components/Insights";
import { ReviewActions } from "../components/ReviewActions";
import { Translations } from "../components/Translations";
import { Badge, Card, Loading, Notice, StateBadge } from "../components/ui";
import { KIND_LABELS } from "../labels";

export function ContentPage({ id }: { id: string }) {
	const content = useContent(id);
	// A failed background refetch keeps the page, and any unsaved text, in place.
	if (!content.data) return <Loading error={content.error} />;
	return <Piece content={content.data} />;
}

function Piece({ content }: { content: ContentDetail }) {
	// Unsaved text: acting on the saved version would not be acting on what the
	// reviewer is looking at.
	const [dirty, setDirty] = useState(false);
	const rejection =
		content.review_state === "rejected"
			? content.review_events.find((event) => event.action === "reject")
			: undefined;

	return (
		<>
			<div>
				<Link
					to={`/campaigns/${content.campaign_id}`}
					className="text-indigo-700 text-sm"
				>
					← {content.campaign.name}
				</Link>
				<div className="mt-1 flex flex-wrap items-center gap-2">
					<h1 className="font-semibold text-2xl">{content.name}</h1>
					<Badge>{content.locale}</Badge>
					<StateBadge state={content.review_state} />
				</div>
				<p className="text-gray-600 text-sm">
					{KIND_LABELS[content.kind]} · {content.brief}
				</p>
			</div>

			{rejection && (
				<Notice tone="error">
					<strong>
						Rejected{rejection.reviewer && ` by ${rejection.reviewer}`}:
					</strong>{" "}
					{rejection.comment}
				</Notice>
			)}
			{content.busy && (
				<Notice>The AI is writing. This page updates when it is done.</Notice>
			)}
			{content.last_error && <Notice tone="error">{content.last_error}</Notice>}
			{content.source_changed && (
				<Notice tone="warning">
					The original text changed after this translation was made.
				</Notice>
			)}

			<div className={content.source ? "grid gap-4 md:grid-cols-2" : ""}>
				{content.source && (
					<Card title={`Original (${content.source.locale})`}>
						<p className="font-medium">{content.source.headline}</p>
						<p className="whitespace-pre-wrap text-sm">{content.source.body}</p>
						<Link
							to={`/content/${content.source.piece_id}`}
							className="text-indigo-700 text-sm"
						>
							Open original
						</Link>
					</Card>
				)}
				<Card title="Text">
					<Editor content={content} onDirtyChange={setDirty} />
					<ReviewActions content={content} dirty={dirty} />
				</Card>
			</div>

			<Insights content={content} />
			<AIPanel content={content} dirty={dirty} />
			<Translations content={content} dirty={dirty} />
			<History content={content} />
		</>
	);
}
