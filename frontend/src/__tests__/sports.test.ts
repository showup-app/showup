// Portions of this file were generated with AI assistance (GitHub Copilot) and human-reviewed afterwards
import { SPORTS, sportIcon } from "../utils/sports";

describe("sports utils", () => {
	it("contains the supported sports", () => {
		expect(SPORTS).toEqual([
			"basketball",
			"soccer",
			"volleyball",
			"badminton",
			"tennis",
			"pickleball",
			"ultimate",
			"hockey",
		]);
	});

	it("returns icons for known sports", () => {
		expect(sportIcon("basketball")).toBe("basketball");
		expect(sportIcon("SOCCER")).toBe("soccer");
		expect(sportIcon("volleyball")).toBe("volleyball");
		expect(sportIcon("badminton")).toBe("badminton");
		expect(sportIcon("tennis")).toBe("tennis");
		expect(sportIcon("pickleball")).toBe("tennis-ball");
		expect(sportIcon("ultimate")).toBe("disc");
		expect(sportIcon("hockey")).toBe("hockey-sticks");
	});

	it("returns the fallback icon for unknown sports", () => {
		expect(sportIcon("cricket")).toBe("run");
	});
});
