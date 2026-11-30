// Portions of this file were generated with AI assistance (GitHub Copilot) and human-reviewed afterwards
import { getGameModalProps, getGamePermissions } from "../utils/game";
import { GameStatus, type GameDetail, type Player } from "../types/game";
import { makeGameDetail } from "./utils/mocks";

const game: GameDetail = makeGameDetail();

describe("game utils", () => {
	beforeAll(() => {
		jest.useFakeTimers();
		jest.setSystemTime(new Date("2027-06-15T12:00:00.000Z"));
	});

	afterAll(() => {
		jest.useRealTimers();
	});

	it("returns available-game permissions", () => {
		expect(getGamePermissions(game, 5, false)).toEqual({
			isFull: false,
			isHost: false,
			isCancelled: false,
			isStarted: false,
			isPlayable: true,
			canManage: true,
			canJoinLeave: true,
		});
	});

	it("returns host, full, cancelled, and started permissions", () => {
		const fullOrStarted = getGamePermissions(
			{
				...game,
				host_id: 5,
				spots_left: 0,
				status: GameStatus.Full,
				starts_at: "2027-06-15T11:00:00.000Z",
				joined: true,
			},
			5,
			false,
		);

		expect(fullOrStarted).toMatchObject({
			isFull: true,
			isHost: true,
			isCancelled: false,
			isStarted: true,
			isPlayable: true,
			canManage: false,
			canJoinLeave: false,
		});

		expect(getGamePermissions({ ...game, status: GameStatus.Cancelled, spots_left: 0 }, 5, true)).toMatchObject({
			isFull: true,
			isCancelled: true,
			isPlayable: false,
			canManage: false,
			canJoinLeave: false,
		});
	});

	it("builds cancel, join, leave, and remove-player modal props", () => {
		const actions = {
			onCancel: jest.fn(),
			onJoin: jest.fn(),
			onLeave: jest.fn(),
			onRemovePlayer: jest.fn(),
		};

		const cancel = getGameModalProps({ type: "cancel" }, actions);
		const join = getGameModalProps({ type: "join" }, actions);
		const leave = getGameModalProps({ type: "leave" }, actions);
		const player: Player = { id: 2, name: "Player One", reputation: 80, games_played: 4, is_new: false };
		const remove = getGameModalProps({ type: "removePlayer", player }, actions);

		expect(cancel.title).toBe("Cancel Game");
		expect(join.title).toBe("Join Game");
		expect(leave.title).toBe("Leave Game");
		expect(remove.message).toContain("Player One");

		cancel.onConfirm();
		join.onConfirm();
		leave.onConfirm();
		remove.onConfirm();

		expect(actions.onCancel).toHaveBeenCalledTimes(1);
		expect(actions.onJoin).toHaveBeenCalledTimes(1);
		expect(actions.onLeave).toHaveBeenCalledTimes(1);
		expect(actions.onRemovePlayer).toHaveBeenCalledWith(player);
	});
});
