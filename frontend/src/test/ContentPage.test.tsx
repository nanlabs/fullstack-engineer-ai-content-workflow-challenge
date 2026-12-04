import { cleanup, fireEvent, screen, waitFor } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { unsavedDrafts } from "../components/Editor";
import { ContentPage } from "../pages/ContentPage";
import { contentDetail, renderWithQuery, stubApi } from "./helpers";

afterEach(() => {
	cleanup();
	unsavedDrafts.clear();
	vi.unstubAllGlobals();
});

const open = () =>
	renderWithQuery(
		<MemoryRouter>
			<ContentPage id="piece-1" />
		</MemoryRouter>,
	);

const button = (name: string) =>
	screen.queryByRole("button", { name }) as HTMLButtonElement | null;

const headline = () => screen.getByLabelText("Headline") as HTMLInputElement;

test("offers exactly the actions the server allows", async () => {
	stubApi(contentDetail({ allowed_actions: ["edit", "approve", "reject"] }));

	open();
	await screen.findByRole("button", { name: "Approve" });

	expect(button("Reject")).not.toBeNull();
	for (const name of ["Mark reviewed", "Reopen", "Regenerate", "Translate"]) {
		expect(button(name)).toBeNull();
	}
});

test("a refetch keeps unsaved text, and saving sends the version it started from", async () => {
	const server = stubApi(contentDetail({ version: 2 }));
	const client = open();
	await screen.findByRole("button", { name: "Approve" });

	fireEvent.change(headline(), { target: { value: "My headline" } });
	server.content = contentDetail({
		version: 5,
		versions: contentDetail().versions.map((version) => ({
			...version,
			headline: "Someone else's headline",
		})),
	});
	await client.invalidateQueries();

	await screen.findByText(/changed by someone else/);
	expect(headline().value).toBe("My headline");
	expect(button("Approve")?.disabled).toBe(true);

	server.writeResponse = () =>
		Response.json(
			{ code: "version_conflict", detail: "This content changed." },
			{ status: 409 },
		);
	fireEvent.click(screen.getByRole("button", { name: "Save" }));

	await screen.findByText("This content changed.");
	expect(server.writes[0]?.body).toMatchObject({
		expected_version: 2,
		headline: "My headline",
	});
	expect(headline().value).toBe("My headline");

	fireEvent.click(
		screen.getByRole("button", { name: "Discard and load latest" }),
	);
	await waitFor(() => expect(headline().value).toBe("Someone else's headline"));
});

test("rejecting requires a reason and sends it", async () => {
	const server = stubApi(contentDetail());
	open();

	fireEvent.click(await screen.findByRole("button", { name: "Reject" }));
	expect(button("Confirm rejection")?.disabled).toBe(true);
	fireEvent.change(screen.getByLabelText("Why is it rejected?"), {
		target: { value: "Too long" },
	});
	fireEvent.click(screen.getByRole("button", { name: "Confirm rejection" }));

	await waitFor(() =>
		expect(server.writes[0]?.body).toMatchObject({
			action: "reject",
			comment: "Too long",
			expected_version: 2,
		}),
	);
});

test("unsaved text survives leaving the page and coming back", async () => {
	stubApi(contentDetail());
	open();
	await screen.findByRole("button", { name: "Approve" });
	fireEvent.change(headline(), { target: { value: "Half written" } });

	cleanup();
	open();

	await screen.findByRole("button", { name: "Approve" });
	expect(headline().value).toBe("Half written");
});

test("translating again goes to the original with both versions", async () => {
	const server = stubApi(
		contentDetail({
			id: "piece-2",
			locale: "es-ES",
			version: 7,
			source_piece_id: "piece-1",
			allowed_actions: ["edit", "retranslate"],
			source: {
				piece_id: "piece-1",
				version: 4,
				locale: "en-US",
				headline: "Stay cold",
				body: "All day.",
			},
		}),
	);
	// Replacing reviewed text asks first.
	vi.stubGlobal("confirm", () => true);
	open();

	fireEvent.click(
		await screen.findByRole("button", { name: "Translate again" }),
	);

	await waitFor(() =>
		expect(server.writes[0]).toMatchObject({
			url: "/api/content/piece-1/generations",
			body: {
				kind: "translate",
				expected_version: 4,
				target_locale: "es-ES",
				expected_target_version: 7,
			},
		}),
	);
});
