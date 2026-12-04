import { useState } from "react";
import { Link } from "react-router";
import { api } from "../api/client";
import { useWrite } from "../api/queries";
import type { ContentDetail } from "../api/types";
import { LOCALES } from "../labels";
import { ProviderSelect } from "./ProviderSelect";
import { Badge, Button, Card, ErrorNotice, Select, StateBadge } from "./ui";

export function Translations({
	content,
	dirty,
}: {
	content: ContentDetail;
	dirty: boolean;
}) {
	const locales = Object.keys(LOCALES).filter(
		(locale) => locale !== content.locale,
	);
	const [locale, setLocale] = useState(
		locales.includes("es-ES") ? "es-ES" : (locales[0] ?? ""),
	);
	const existing = content.translations.find((item) => item.locale === locale);
	const [provider, setProvider] = useState("");
	const translate = useWrite(() =>
		api.generate(content.id, {
			kind: "translate",
			expected_version: content.version,
			target_locale: locale,
			expected_target_version: existing?.version ?? null,
			provider: provider || undefined,
		}),
	);
	const canTranslate = content.allowed_actions.includes("translate");
	if (
		content.source_piece_id ||
		(!canTranslate && !content.translations.length)
	)
		return null;

	const blocked = existing?.busy
		? "This translation is being written."
		: existing?.review_state === "approved"
			? "This translation is approved. Reopen it to translate again."
			: existing?.review_state === "rejected"
				? "This translation was rejected. Open it to translate again with the feedback."
				: null;

	function start() {
		if (
			existing?.review_state === "reviewed" &&
			!window.confirm(`Replace the reviewed ${locale} translation?`)
		)
			return;
		translate.mutate();
	}

	return (
		<Card title="Translations">
			{content.translations.length > 0 && (
				<ul className="divide-y divide-gray-100">
					{content.translations.map((item) => (
						<li
							key={item.id}
							className="flex flex-wrap items-center gap-2 py-2"
						>
							<Link
								to={`/content/${item.id}`}
								className="mr-auto text-indigo-700 text-sm"
							>
								{LOCALES[item.locale] ?? item.locale}
								{item.headline && ` · ${item.headline}`}
							</Link>
							{item.busy && <Badge>AI is writing…</Badge>}
							{item.last_error && (
								<Badge className="bg-red-100 text-red-800">AI failed</Badge>
							)}
							{item.source_changed && (
								<Badge className="bg-amber-100 text-amber-900">
									Source changed
								</Badge>
							)}
							<StateBadge state={item.review_state} />
						</li>
					))}
				</ul>
			)}
			{canTranslate && (
				<>
					<div className="flex flex-wrap items-end gap-2">
						<div className="min-w-56">
							<Select
								label="Target language"
								value={locale}
								onChange={(event) => setLocale(event.target.value)}
							>
								{locales.map((code) => (
									<option key={code} value={code}>
										{LOCALES[code]}
									</option>
								))}
							</Select>
						</div>
						<Button
							variant="primary"
							disabled={dirty || translate.isPending || blocked !== null}
							onClick={start}
						>
							{existing ? "Translate again" : "Translate"}
						</Button>
					</div>
					<ProviderSelect value={provider} onChange={setProvider} />
					{blocked && <p className="text-gray-500 text-sm">{blocked}</p>}
					<ErrorNotice error={translate.error} />
				</>
			)}
		</Card>
	);
}
