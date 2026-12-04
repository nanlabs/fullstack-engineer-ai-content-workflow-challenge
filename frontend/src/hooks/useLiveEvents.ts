import { type QueryClient, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";

export type LiveStatus = "connecting" | "live" | "reconnecting";

const MAX_DELAY_MS = 3_000;

/**
 * Events carry no data, only "something changed". Everything on screen is
 * refetched: pieces affect each other (a source edit flags its translations)
 * and the data is small.
 */
async function refetchAll(queryClient: QueryClient) {
	// Cancel first: a request that started before the change may answer after it.
	await queryClient.cancelQueries();
	await queryClient.invalidateQueries();
}

export function useLiveEvents(): LiveStatus {
	const queryClient = useQueryClient();
	const [status, setStatus] = useState<LiveStatus>("connecting");

	useEffect(() => {
		let source: EventSource;
		let retry: number | undefined;
		let delay = 1000;

		function connect() {
			source = new EventSource("/api/events");
			const refresh = () => void refetchAll(queryClient);
			source.addEventListener("ready", () => {
				delay = 1000;
				setStatus("live");
				// We may have missed changes while disconnected.
				refresh();
			});
			source.addEventListener("change", refresh);
			source.addEventListener("resync", refresh);
			source.onerror = () => {
				setStatus("reconnecting");
				// The browser retries dropped connections by itself, but gives up for
				// good on an HTTP error such as the proxy's 502 while the API restarts.
				if (source.readyState === EventSource.CLOSED) {
					source.close();
					retry = window.setTimeout(connect, delay);
					delay = Math.min(delay * 2, MAX_DELAY_MS);
				}
			};
		}

		connect();
		return () => {
			window.clearTimeout(retry);
			source.close();
		};
	}, [queryClient]);

	return status;
}
