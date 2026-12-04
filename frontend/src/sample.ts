import { api } from "./api/client";

/** A ready-made campaign, so the AI features are one click from a fresh start. */
export async function createSampleCampaign() {
	const campaign = await api.createCampaign({
		name: "ACME Trail Bottle launch",
		brief:
			"Launch a 750 ml insulated steel bottle for hikers. Keeps drinks cold for 24 hours. Available from March.",
		brand_voice: "Confident, outdoorsy, plain words. No hype.",
		source_locale: "en-US",
	});
	await api.createPiece(campaign.id, {
		kind: "headline",
		name: "Landing page hero",
		brief: "Headline and one supporting sentence for the product page.",
	});
	await api.createPiece(campaign.id, {
		kind: "social_post",
		name: "Launch post",
		brief: "A short social post announcing the launch.",
		initial_text: {
			headline: "Cold water at the summit",
			body: "The ACME Trail Bottle keeps drinks cold for 24 hours. Available from March.",
		},
	});
	return campaign;
}
