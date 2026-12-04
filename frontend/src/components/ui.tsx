import type {
	ButtonHTMLAttributes,
	InputHTMLAttributes,
	ReactNode,
	SelectHTMLAttributes,
	TextareaHTMLAttributes,
} from "react";
import { useId } from "react";
import type { ReviewState } from "../api/types";
import { STATE_LABELS } from "../labels";

const BUTTON = {
	primary: "bg-indigo-600 text-white hover:bg-indigo-700",
	secondary: "border border-gray-300 bg-white hover:bg-gray-50",
	approve: "bg-green-700 text-white hover:bg-green-800",
	danger: "bg-red-600 text-white hover:bg-red-700",
};

export function Button({
	variant = "secondary",
	className = "",
	...props
}: ButtonHTMLAttributes<HTMLButtonElement> & {
	variant?: keyof typeof BUTTON;
}) {
	return (
		<button
			type="button"
			className={`rounded-md px-3 py-1.5 font-medium text-sm disabled:cursor-not-allowed disabled:opacity-50 ${BUTTON[variant]} ${className}`}
			{...props}
		/>
	);
}

const CONTROL =
	"mt-1 w-full rounded-md border border-gray-300 bg-white px-3 py-1.5 text-sm read-only:bg-gray-50 disabled:bg-gray-50";

/**
 * The label points at the control instead of wrapping it: a wrapping label
 * would include a textarea's content in the control's accessible name.
 */
function Labeled({
	label,
	children,
}: {
	label: string;
	children: (id: string) => ReactNode;
}) {
	const id = useId();
	return (
		<div>
			<label htmlFor={id} className="block text-gray-700 text-sm">
				{label}
			</label>
			{children(id)}
		</div>
	);
}

export function Input({
	label,
	...props
}: InputHTMLAttributes<HTMLInputElement> & { label: string }) {
	return (
		<Labeled label={label}>
			{(id) => <input id={id} className={CONTROL} {...props} />}
		</Labeled>
	);
}

export function TextArea({
	label,
	...props
}: TextareaHTMLAttributes<HTMLTextAreaElement> & { label: string }) {
	return (
		<Labeled label={label}>
			{(id) => <textarea id={id} className={CONTROL} rows={3} {...props} />}
		</Labeled>
	);
}

export function Select({
	label,
	...props
}: SelectHTMLAttributes<HTMLSelectElement> & { label: string }) {
	return (
		<Labeled label={label}>
			{(id) => <select id={id} className={CONTROL} {...props} />}
		</Labeled>
	);
}

export function Card({
	title,
	children,
}: {
	title?: string;
	children: ReactNode;
}) {
	return (
		<section className="space-y-3 rounded-lg border border-gray-200 bg-white p-4 shadow-sm">
			{title && <h2 className="font-semibold">{title}</h2>}
			{children}
		</section>
	);
}

const STATE_STYLES: Record<ReviewState, string> = {
	draft: "bg-gray-100 text-gray-700",
	ai_suggested: "bg-violet-100 text-violet-800",
	reviewed: "bg-blue-100 text-blue-800",
	approved: "bg-green-100 text-green-800",
	rejected: "bg-red-100 text-red-800",
};

export function Badge({
	children,
	className = "bg-gray-100 text-gray-700",
}: {
	children: ReactNode;
	className?: string;
}) {
	return (
		<span
			className={`inline-block rounded-full px-2 py-0.5 font-medium text-xs ${className}`}
		>
			{children}
		</span>
	);
}

export function StateBadge({
	state,
	count,
}: {
	state: ReviewState;
	count?: number;
}) {
	return (
		<Badge className={STATE_STYLES[state]}>
			{count !== undefined && `${count} `}
			{STATE_LABELS[state]}
		</Badge>
	);
}

const NOTICE = {
	error: "border-red-300 bg-red-50 text-red-800",
	warning: "border-amber-300 bg-amber-50 text-amber-900",
	info: "border-indigo-300 bg-indigo-50 text-indigo-900",
};

export function Notice({
	tone = "info",
	children,
}: {
	tone?: keyof typeof NOTICE;
	children: ReactNode;
}) {
	return (
		<div
			role={tone === "error" ? "alert" : "status"}
			className={`rounded-md border px-3 py-2 text-sm ${NOTICE[tone]}`}
		>
			{children}
		</div>
	);
}

export function ErrorNotice({ error }: { error: Error | null }) {
	return error ? <Notice tone="error">{error.message}</Notice> : null;
}

/** The loading and failure states every page shares. */
export function Loading({ error }: { error: Error | null }) {
	return error ? (
		<ErrorNotice error={error} />
	) : (
		<p className="text-gray-500">Loading…</p>
	);
}
