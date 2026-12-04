// Mirrors backend/src/app/schemas.py.

export type ReviewState =
	| "draft"
	| "ai_suggested"
	| "reviewed"
	| "approved"
	| "rejected";

export type ContentKind =
	| "headline"
	| "product_description"
	| "ad_copy"
	| "social_post";

export type PieceAction =
	| "edit"
	| "mark_reviewed"
	| "approve"
	| "reject"
	| "reopen"
	| "generate"
	| "translate"
	| "analyze"
	| "retranslate";

export type ReviewAction = "mark_reviewed" | "approve" | "reject" | "reopen";

export type GenerationKind = "generate" | "translate" | "analyze";

export interface Campaign {
	id: string;
	name: string;
	brief: string;
	brand_voice: string | null;
	source_locale: string;
	created_at: string;
}

export interface CampaignSummary extends Campaign {
	state_counts: Partial<Record<ReviewState, number>>;
}

export interface PieceSummary {
	id: string;
	campaign_id: string;
	kind: ContentKind;
	name: string;
	brief: string;
	locale: string;
	source_piece_id: string | null;
	review_state: ReviewState;
	version: number;
	updated_at: string;
	headline: string | null;
	busy: boolean;
	source_changed: boolean;
	last_error: string | null;
}

export interface CampaignDetail extends Campaign {
	pieces: PieceSummary[];
}

export interface Version {
	id: string;
	number: number;
	headline: string;
	body: string;
	origin: "human" | "ai_generation" | "ai_translation";
	generation_id: string | null;
	source_version_id: string | null;
	analysis: { keywords: string[]; tone: string; sentiment: string } | null;
	localization: { notes: string[]; back_translation: string } | null;
	created_at: string;
}

export interface Generation {
	id: string;
	piece_id: string;
	kind: GenerationKind;
	target_version_id: string | null;
	provider: string;
	model: string;
	prompt_version: string;
	instructions: string | null;
	status: "running" | "succeeded" | "failed";
	error_code: string | null;
	error_message: string | null;
	input_tokens: number | null;
	output_tokens: number | null;
	latency_ms: number | null;
	created_at: string;
	finished_at: string | null;
}

export interface ReviewEvent {
	id: string;
	version_id: string;
	action: ReviewAction | "edit" | "ai_result";
	from_state: ReviewState;
	to_state: ReviewState;
	comment: string | null;
	reviewer: string | null;
	created_at: string;
}

export interface SourceText {
	piece_id: string;
	version: number;
	locale: string;
	headline: string;
	body: string;
}

export interface ContentDetail extends PieceSummary {
	campaign: Campaign;
	allowed_actions: PieceAction[];
	/** Newest first; the first one is the current text. */
	versions: Version[];
	generations: Generation[];
	review_events: ReviewEvent[];
	source: SourceText | null;
	translations: PieceSummary[];
}

export interface Providers {
	default: string;
	providers: { name: string; model: string; is_fake: boolean }[];
}
