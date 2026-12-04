import {
	QueryClient,
	useMutation,
	useQuery,
	useQueryClient,
} from "@tanstack/react-query";
import { ApiError, api } from "./client";
import type { ContentDetail } from "./types";

export function createQueryClient() {
	return new QueryClient({
		defaultOptions: {
			queries: {
				// A 4xx answer will not change by asking again.
				retry: (failures, error) =>
					failures < 2 && !(error instanceof ApiError && error.status < 500),
			},
		},
	});
}

export const useCampaigns = () =>
	useQuery({
		queryKey: ["campaigns"],
		queryFn: ({ signal }) => api.campaigns(signal),
	});

export const useCampaign = (id: string) =>
	useQuery({
		queryKey: ["campaigns", id],
		queryFn: ({ signal }) => api.campaign(id, signal),
	});

export const useContent = (id: string) =>
	useQuery({
		queryKey: ["content", id],
		queryFn: ({ signal }) => api.content(id, signal),
		// A run that died silently sends no event; reading the piece expires it.
		refetchInterval: (query) => (query.state.data?.busy ? 30_000 : false),
	});

export const useProviders = () =>
	useQuery({
		queryKey: ["providers"],
		queryFn: ({ signal }) => api.providers(signal),
	});

/**
 * Every write goes through here. Afterwards, successful or not, everything is
 * refetched: a conflict means our copy is the stale one.
 */
export function useWrite<Input, Output>(
	write: (input: Input) => Promise<Output>,
	onSuccess?: (output: Output) => void,
) {
	const queryClient = useQueryClient();
	return useMutation({
		mutationFn: write,
		onSuccess,
		onSettled: () => queryClient.invalidateQueries(),
	});
}

/** Show a write's response right away instead of waiting for the refetch. */
export function useShowContent() {
	const queryClient = useQueryClient();
	return async (content: ContentDetail) => {
		const queryKey = ["content", content.id];
		await queryClient.cancelQueries({ queryKey });
		queryClient.setQueryData(queryKey, content);
	};
}
