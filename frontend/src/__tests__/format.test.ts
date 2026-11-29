// Portions of this file were generated with AI assistance (GitHub Copilot) and human-reviewed afterwards
import {
	capitalize,
	cityFromAddress,
	formatCost,
	formatLongDate,
	formatShortDate,
	formatSpotsLeft,
	formatTime,
	formatTimeRange,
	getJoinButtonText,
} from "../utils/format";
import { type Game, type GameDetail } from "../types/game";
import type { User } from "../types/auth";
import { makeGame, makeGameDetail } from "./utils/mocks";

const user: User = {
	id: 5,
	email: "player@example.com",
	name: "Test Player",
	reputation: 80,
};

const game: Game = makeGame();

describe("format utils", () => {
	it("formats dates and costs", () => {
		const iso = "2027-06-15T18:00:00.000Z";

		expect(formatLongDate(iso)).toContain("June");
		expect(formatLongDate(iso)).toContain("2027");
		expect(formatShortDate(iso)).toContain("Jun");
		expect(formatTime(iso)).toMatch(/\d{1,2}:\d{2}\s[AP]M/);
		expect(formatCost(0)).toBe("Free");
		expect(formatCost(12.5)).toBe("$12.50");
	});

	it("formats a time range", () => {
		const iso = "2027-06-15T18:00:00.000Z";
		const end = new Date(new Date(iso).getTime() + 90 * 60_000).toISOString();

		expect(formatTimeRange(iso, 90)).toBe(`${formatTime(iso)} – ${formatTime(end)}`);
	});

	it("formats addresses and simple text", () => {
		expect(cityFromAddress("6550 Bonsor Ave, Burnaby")).toBe("Burnaby");
		expect(cityFromAddress("Burnaby")).toBe("Burnaby");
		expect(capitalize("soccer")).toBe("Soccer");
	});

	it("formats spot counts", () => {
		expect(formatSpotsLeft(-1)).toBe("Full");
		expect(formatSpotsLeft(0)).toBe("Full");
		expect(formatSpotsLeft(1)).toBe("1 spot left");
		expect(formatSpotsLeft(2)).toBe("2 spots left");
	});

	it("returns join button text for submitting and joined states", () => {
		expect(getJoinButtonText({ ...game, joined: true }, user, false, true)).toBe("Leaving...");
		expect(getJoinButtonText(game, user, false, true)).toBe("Joining...");
		expect(getJoinButtonText({ ...game, joined: true }, user, true)).toBe("Leave");
		expect(getJoinButtonText({ ...game, joined: true }, user)).toBe("Joined");
	});

	it("returns join button text for host, full, and available games", () => {
		expect(getJoinButtonText({ ...game, host_id: user.id }, user)).toBe("Hosting");
		expect(getJoinButtonText({ ...game, spots: 0 }, user)).toBe("Full");

		const detail: GameDetail = makeGameDetail({ spots_left: 0 });
		expect(getJoinButtonText(detail, user)).toBe("Full");
		expect(getJoinButtonText(game, user)).toBe("Join");
	});
});
