import type {
	Campaign,
	CampaignDetail,
	CampaignSummary,
	ContentDetail,
	ContentKind,
	Generation,
	GenerationKind,
	Providers,
	ReviewAction,
} from "./types";

export class ApiError extends Error {
	constructor(
		readonly status: number,
		readonly code: string,
		message: string,
	) {
		super(message);
	}
}

async function request<T>(
	path: string,
	method = "GET",
	body?: unknown,
	signal?: AbortSignal,
): Promise<T> {
	const response = await fetch(`/api${path}`, {
		method,
		signal,
		headers: body ? { "Content-Type": "application/json" } : undefined,
		body: body ? JSON.stringify(body) : undefined,
	});
	if (!response.ok) {
		// A proxy error page has no JSON body.
		const error = await response.json().catch(() => null);
		throw new ApiError(
			response.status,
			error?.code ?? "unavailable",
			error?.detail ?? "The server is unavailable. Try again shortly.",
		);
	}
	return response.json();
}

export interface NewCampaign {
	name: string;
	brief: string;
	brand_voice?: string;
	source_locale: string;
}

export interface NewPiece {
	kind: ContentKind;
	name: string;
	brief: string;
	initial_text?: { headline: string; body: string };
}

export interface NewGeneration {
	kind: GenerationKind;
	expected_version: number;
	instructions?: string;
	provider?: string;
	target_locale?: string;
	expected_target_version?: number | null;
}

export const api = {
	campaigns: (signal?: AbortSignal) =>
		request<CampaignSummary[]>("/campaigns", "GET", undefined, signal),
	campaign: (id: string, signal?: AbortSignal) =>
		request<CampaignDetail>(`/campaigns/${id}`, "GET", undefined, signal),
	createCampaign: (data: NewCampaign) =>
		request<Campaign>("/campaigns", "POST", data),
	createPiece: (campaignId: string, data: NewPiece) =>
		request<ContentDetail>(`/campaigns/${campaignId}/content`, "POST", data),
	content: (id: string, signal?: AbortSignal) =>
		request<ContentDetail>(`/content/${id}`, "GET", undefined, signal),
	editText: (
		id: string,
		data: {
			expected_version: number;
			headline: string;
			body: string;
			reviewer?: string;
		},
	) => request<ContentDetail>(`/content/${id}/text`, "PUT", data),
	transition: (
		id: string,
		data: {
			expected_version: number;
			action: ReviewAction;
			comment?: string;
			reviewer?: string;
		},
	) => request<ContentDetail>(`/content/${id}/transitions`, "POST", data),
	generate: (id: string, data: NewGeneration) =>
		request<Generation>(`/content/${id}/generations`, "POST", data),
	providers: (signal?: AbortSignal) =>
		request<Providers>("/providers", "GET", undefined, signal),
};
