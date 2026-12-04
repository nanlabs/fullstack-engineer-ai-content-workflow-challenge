import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { useCampaign, useWrite } from "../api/queries";
import type { ContentKind, ReviewState } from "../api/types";
import {
	Badge,
	Button,
	Card,
	ErrorNotice,
	Input,
	Loading,
	Select,
	StateBadge,
	TextArea,
} from "../components/ui";
import { KIND_LABELS, STATE_LABELS } from "../labels";

export function CampaignPage({ id }: { id: string }) {
	const campaign = useCampaign(id);
	const [filter, setFilter] = useState<ReviewState | "all">("all");

	if (!campaign.data) return <Loading error={campaign.error} />;
	const pieces = campaign.data.pieces.filter(
		(piece) => filter === "all" || piece.review_state === filter,
	);

	return (
		<>
			<div>
				<h1 className="font-semibold text-2xl">{campaign.data.name}</h1>
				<p className="mt-1 text-gray-600">{campaign.data.brief}</p>
				{campaign.data.brand_voice && (
					<p className="mt-1 text-gray-500 text-sm">
						Voice: {campaign.data.brand_voice}
					</p>
				)}
			</div>
			<div className="max-w-xs">
				<Select
					label="Filter by state"
					value={filter}
					onChange={(event) =>
						setFilter(event.target.value as ReviewState | "all")
					}
				>
					<option value="all">All states</option>
					{Object.entries(STATE_LABELS).map(([state, label]) => (
						<option key={state} value={state}>
							{label}
						</option>
					))}
				</Select>
			</div>
			{pieces.length === 0 ? (
				<p className="text-gray-500">No content pieces to show.</p>
			) : (
				<ul className="divide-y divide-gray-200 rounded-lg border border-gray-200 bg-white">
					{pieces.map((piece) => (
						<li key={piece.id}>
							<Link
								to={`/content/${piece.id}`}
								className="flex flex-wrap items-center gap-2 px-4 py-3 hover:bg-gray-50"
							>
								<span className="mr-auto">
									<span className="font-medium">{piece.name}</span>
									<span className="block text-gray-500 text-sm">
										{KIND_LABELS[piece.kind]}
										{piece.source_piece_id && " · translation"}
										{piece.headline && ` · ${piece.headline}`}
									</span>
								</span>
								{piece.busy && <Badge>AI is writing…</Badge>}
								{piece.last_error && (
									<Badge className="bg-red-100 text-red-800">AI failed</Badge>
								)}
								{piece.source_changed && (
									<Badge className="bg-amber-100 text-amber-900">
										Source changed
									</Badge>
								)}
								<Badge>{piece.locale}</Badge>
								<StateBadge state={piece.review_state} />
							</Link>
						</li>
					))}
				</ul>
			)}
			<NewPieceForm campaignId={id} />
		</>
	);
}

const EMPTY = {
	kind: "headline" as ContentKind,
	name: "",
	brief: "",
	headline: "",
	body: "",
};

function NewPieceForm({ campaignId }: { campaignId: string }) {
	const navigate = useNavigate();
	const [form, setForm] = useState(EMPTY);
	const create = useWrite(
		(data: typeof EMPTY) =>
			api.createPiece(campaignId, {
				kind: data.kind,
				name: data.name,
				brief: data.brief,
				// Either field means there is text; the form then requires both.
				initial_text:
					data.headline || data.body
						? { headline: data.headline, body: data.body }
						: undefined,
			}),
		(piece) => navigate(`/content/${piece.id}`),
	);
	const set = (field: keyof typeof form) => ({
		value: form[field],
		onChange: (event: { target: { value: string } }) =>
			setForm({ ...form, [field]: event.target.value }),
	});

	function submit(event: FormEvent) {
		event.preventDefault();
		create.mutate(form);
	}

	return (
		<Card title="New content piece">
			<form onSubmit={submit} className="space-y-3">
				<Select label="Type" {...set("kind")}>
					{Object.entries(KIND_LABELS).map(([kind, label]) => (
						<option key={kind} value={kind}>
							{label}
						</option>
					))}
				</Select>
				<Input label="Name" required maxLength={120} {...set("name")} />
				<TextArea
					label="What should it say?"
					required
					maxLength={2000}
					{...set("brief")}
				/>
				<details open={form.headline || form.body ? true : undefined}>
					<summary className="cursor-pointer text-gray-600 text-sm">
						I already have text
					</summary>
					<div className="mt-2 space-y-3">
						<Input
							label="Headline"
							required={form.body !== ""}
							maxLength={300}
							{...set("headline")}
						/>
						<TextArea
							label="Body"
							required={form.headline !== ""}
							maxLength={10000}
							{...set("body")}
						/>
					</div>
				</details>
				<ErrorNotice error={create.error} />
				<Button type="submit" variant="primary" disabled={create.isPending}>
					Add content
				</Button>
			</form>
		</Card>
	);
}
