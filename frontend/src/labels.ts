import type { ContentKind, ReviewState } from "./api/types";

export const STATE_LABELS: Record<ReviewState, string> = {
	draft: "Draft",
	ai_suggested: "Suggested by AI",
	reviewed: "Reviewed",
	approved: "Approved",
	rejected: "Rejected",
};

export const KIND_LABELS: Record<ContentKind, string> = {
	headline: "Headline",
	product_description: "Product description",
	ad_copy: "Ad copy",
	social_post: "Social post",
};

export const LOCALES: Record<string, string> = {
	"en-US": "English (US)",
	"en-GB": "English (UK)",
	"es-ES": "Spanish (Spain)",
	"es-419": "Spanish (Latin America)",
	"pt-BR": "Portuguese (Brazil)",
	"fr-FR": "French",
	"de-DE": "German",
	"it-IT": "Italian",
	"ja-JP": "Japanese",
};

export function formatTime(iso: string) {
	return new Date(iso).toLocaleString();
}
