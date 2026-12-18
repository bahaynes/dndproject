import { render, screen, waitFor } from '@testing-library/svelte';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import AdminShipPage from './+page.svelte';

const mockApi = vi.fn();

vi.mock('$lib/api', () => ({
	api: (...args: unknown[]) => mockApi(...args)
}));

vi.mock('$lib/auth', () => ({
	auth: {
		subscribe: (
			run: (value: { isAuthenticated: boolean; user: { id: number; role: string } }) => void
		) => {
			run({ isAuthenticated: true, user: { id: 1, role: 'admin' } });
			return () => {};
		}
	}
}));

describe('Admin Campaign Settings Page', () => {
	beforeEach(() => {
		vi.clearAllMocks();
	});

	it('renders the Discord bot invite link in Discord Role Mapping', async () => {
		mockApi.mockImplementation((method: string, path: string) => {
			if (method === 'GET' && path === '/ship/') {
				return Promise.resolve({ id: 1, name: 'Crossroads Keep', motd: '', starting_gold: 100 });
			}
			if (method === 'GET' && path === '/admin/presets') {
				return Promise.resolve([]);
			}
			if (method === 'GET' && path === '/campaigns/current/discord-roles') {
				return Promise.resolve({
					roles: [],
					dm_role_id: null,
					player_role_id: null,
					bot_connected: false,
					warning:
						"The bot isn't in this server, so role names can't be listed. Paste role IDs instead."
				});
			}
			if (method === 'GET' && path === '/campaigns/current/members') {
				return Promise.resolve([]);
			}
			if (method === 'GET' && path === '/campaigns/bot-invite-url') {
				return Promise.resolve({
					url: 'https://discord.com/oauth2/authorize?client_id=999&scope=bot&permissions=0'
				});
			}
			return Promise.resolve(null);
		});

		render(AdminShipPage);

		const inviteLink = await waitFor(() =>
			screen.getByRole('link', { name: /Invite Bot to Discord/i })
		);
		expect(inviteLink).toHaveAttribute(
			'href',
			'https://discord.com/oauth2/authorize?client_id=999&scope=bot&permissions=0'
		);
		expect(screen.getByText(/Optional: Invite the Discord Bot/i)).toBeInTheDocument();
		expect(screen.getByRole('button', { name: /Copy Link/i })).toBeInTheDocument();
	});
});
