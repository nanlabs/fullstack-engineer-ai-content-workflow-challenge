import { type FormEvent, useState } from "react";
import { Link, useNavigate } from "react-router";
import { api } from "../api/client";
import { useCampaigns, useWrite } from "../api/queries";
import type { ReviewState } from "../api/types";
import {
	Button,
	Card,
	ErrorNotice,
	Input,
	Loading,
	Select,
	StateBadge,
	TextArea,
} from "../components/ui";
import { LOCALES, STATE_LABELS } from "../labels";
import { createSampleCampaign } from "../sample";

export function DashboardPage() {
	const campaigns = useCampaigns();
	const navigate = useNavigate();
	const sample = useWrite(createSampleCampaign, (campaign) =>
		navigate(`/campaigns/${campaign.id}`),
	);

	return (
		<>
			<div className="flex items-center justify-between">
				<h1 className="font-semibold text-2xl">Campaigns</h1>
				<Button disabled={sample.isPending} onClick={() => sample.mutate()}>
					Create sample campaign
				</Button>
			</div>
			<ErrorNotice error={sample.error} />
			{!campaigns.data ? (
				<Loading error={campaigns.error} />
			) : campaigns.data.length === 0 ? (
				<p className="text-gray-500">No campaigns yet.</p>
			) : (
				<ul className="grid gap-3 sm:grid-cols-2">
					{campaigns.data.map((campaign) => (
						<li key={campaign.id}>
							<Link to={`/campaigns/${campaign.id}`} className="block h-full">
								<Card title={campaign.name}>
									<p className="line-clamp-2 text-gray-600 text-sm">
										{campaign.brief}
									</p>
									<div className="flex flex-wrap gap-1">
										{(Object.keys(STATE_LABELS) as ReviewState[]).map(
											(state) =>
												campaign.state_counts[state] ? (
													<StateBadge
														key={state}
														state={state}
														count={campaign.state_counts[state]}
													/>
												) : null,
										)}
									</div>
								</Card>
							</Link>
						</li>
					))}
				</ul>
			)}
			<NewCampaignForm />
		</>
	);
}

function NewCampaignForm() {
	const navigate = useNavigate();
	const [form, setForm] = useState({
		name: "",
		brief: "",
		brand_voice: "",
		source_locale: "en-US",
	});
	const create = useWrite(api.createCampaign, (campaign) =>
		navigate(`/campaigns/${campaign.id}`),
	);
	const set = (field: keyof typeof form) => ({
		value: form[field],
		onChange: (event: { target: { value: string } }) =>
			setForm({ ...form, [field]: event.target.value }),
	});

	function submit(event: FormEvent) {
		event.preventDefault();
		create.mutate({ ...form, brand_voice: form.brand_voice || undefined });
	}

	return (
		<Card title="New campaign">
			<form onSubmit={submit} className="space-y-3">
				<Input label="Name" required maxLength={120} {...set("name")} />
				<TextArea label="Brief" required maxLength={4000} {...set("brief")} />
				<Input
					label="Brand voice (optional)"
					maxLength={1000}
					{...set("brand_voice")}
				/>
				<Select label="Source language" {...set("source_locale")}>
					{Object.entries(LOCALES).map(([code, name]) => (
						<option key={code} value={code}>
							{name}
						</option>
					))}
				</Select>
				<ErrorNotice error={create.error} />
				<Button type="submit" variant="primary" disabled={create.isPending}>
					Create campaign
				</Button>
			</form>
		</Card>
	);
}
