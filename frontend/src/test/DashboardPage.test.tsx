import { cleanup, screen } from "@testing-library/react";
import { MemoryRouter } from "react-router";
import { afterEach, expect, test, vi } from "vitest";
import { DashboardPage } from "../pages/DashboardPage";
import { renderWithQuery } from "./helpers";

afterEach(() => {
	cleanup();
	vi.unstubAllGlobals();
});

test("shows each campaign with its review state counts", async () => {
	vi.stubGlobal("fetch", async () =>
		Response.json([
			{
				id: "campaign-1",
				name: "Launch",
				brief: "Launch it.",
				state_counts: { approved: 2, rejected: 1 },
			},
		]),
	);

	renderWithQuery(
		<MemoryRouter>
			<DashboardPage />
		</MemoryRouter>,
	);

	expect(await screen.findByText("Launch")).toBeDefined();
	expect(screen.getByText("2 Approved")).toBeDefined();
	expect(screen.getByText("1 Rejected")).toBeDefined();
});
