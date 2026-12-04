import { useSyncExternalStore } from "react";

// There are no accounts; reviewers may sign their actions with a name.
const KEY = "reviewer";
const listeners = new Set<() => void>();

function subscribe(listener: () => void) {
	listeners.add(listener);
	return () => listeners.delete(listener);
}

function read() {
	return window.localStorage?.getItem(KEY) ?? "";
}

export function useReviewer(): [string, (name: string) => void] {
	const name = useSyncExternalStore(subscribe, read);
	return [
		name,
		(next) => {
			window.localStorage?.setItem(KEY, next);
			for (const listener of listeners) listener();
		},
	];
}
