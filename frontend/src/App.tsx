import { BrowserRouter, Link, Route, Routes, useParams } from "react-router";
import { useProviders } from "./api/queries";
import { Badge, Notice } from "./components/ui";
import { useLiveEvents } from "./hooks/useLiveEvents";
import { useReviewer } from "./hooks/useReviewer";
import { CampaignPage } from "./pages/CampaignPage";
import { ContentPage } from "./pages/ContentPage";
import { DashboardPage } from "./pages/DashboardPage";

export function App() {
	return (
		<BrowserRouter>
			<Layout />
		</BrowserRouter>
	);
}

function Layout() {
	const live = useLiveEvents();
	const providers = useProviders();
	const [reviewer, setReviewer] = useReviewer();
	const fake = providers.data?.providers.some((provider) => provider.is_fake);

	return (
		<div className="min-h-screen bg-gray-50 text-gray-900">
			<header className="border-gray-200 border-b bg-white">
				<div className="mx-auto flex max-w-5xl flex-wrap items-center gap-3 px-4 py-3">
					<Link to="/" className="mr-auto font-semibold">
						ACME Content Workflow
					</Link>
					<Badge
						className={
							live === "live"
								? "bg-green-100 text-green-800"
								: "bg-amber-100 text-amber-900"
						}
					>
						{live === "live" ? "Live" : `${live}…`}
					</Badge>
					<input
						aria-label="Your name"
						placeholder="Your name (optional)"
						maxLength={80}
						value={reviewer}
						onChange={(event) => setReviewer(event.target.value)}
						className="rounded-md border border-gray-300 px-2 py-1 text-sm"
					/>
				</div>
			</header>
			<main className="mx-auto max-w-5xl space-y-4 px-4 py-6">
				{fake && (
					<Notice tone="warning">
						No AI key is configured. Drafts and translations come from an
						offline fake provider and are placeholder text.
					</Notice>
				)}
				<Routes>
					<Route path="/" element={<DashboardPage />} />
					<Route path="/campaigns/:id" element={<ById page={CampaignPage} />} />
					<Route path="/content/:id" element={<ById page={ContentPage} />} />
					<Route path="*" element={<p>Page not found.</p>} />
				</Routes>
			</main>
		</div>
	);
}

/** Keyed by id, so moving between pieces never carries form state across. */
function ById({
	page: Page,
}: {
	page: (props: { id: string }) => React.ReactNode;
}) {
	const { id = "" } = useParams();
	return <Page key={id} id={id} />;
}
