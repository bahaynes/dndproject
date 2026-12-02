import { fireEvent, render, screen, waitFor } from '@testing-library/svelte';
import { beforeEach, describe, expect, test, vi } from 'vitest';
import CampaignLanding from '../lib/components/CampaignLanding.svelte';
import HomePage from '../routes/+page.svelte';
import CampaignSlugPage from '../routes/c/[slug]/+page.svelte';
import AdminLandingPage from '../routes/admin/landing/+page.svelte';
import { api } from '$lib/api';
import { auth } from '$lib/auth';
import { page } from '$app/stores';
import type { PublicLandingPage } from '$lib/types';

vi.mock('$app/navigation', () => ({ goto: vi.fn() }));

vi.mock('$app/stores', () => {
	let value: Record<string, unknown> = {
		params: { slug: 'rattleguard' },
		url: { pathname: '/c/rattleguard' }
	};
	const subscribers = new Set<(v: Record<string, unknown>) => void>();
	return {
		page: {
			subscribe: (fn: (v: Record<string, unknown>) => void) => {
				fn(value);
				subscribers.add(fn);
				return () => subscribers.delete(fn);
			},
			set: (v: Record<string, unknown>) => {
				value = v;
				subscribers.forEach((fn) => fn(value));
			}
		}
	};
});

vi.mock('$lib/auth', () => {
	let value: Record<string, unknown> = {
		isAuthenticated: false,
		token: null,
		user: null,
		campaign: null
	};
	const subscribers = new Set<(v: Record<string, unknown>) => void>();
	return {
		auth: {
			subscribe: (fn: (v: Record<string, unknown>) => void) => {
				fn(value);
				subscribers.add(fn);
				return () => subscribers.delete(fn);
			},
			set: (v: Record<string, unknown>) => {
				value = v;
				subscribers.forEach((fn) => fn(value));
			}
		},
		login: vi.fn(),
		logout: vi.fn()
	};
});

vi.mock('$lib/api', () => ({
	api: vi.fn()
}));

const sampleLanding: PublicLandingPage = {
	slug: 'rattleguard',
	campaign_name: 'Rattleguard',
	title: 'Rattleguard & The High Fjords',
	tagline: 'Be back behind the braziers before dark.',
	hero_image_url: '/api/landing/by-slug/rattleguard/hero-image?v=123',
	hero_image_alt: 'Brazier wall overlooking the fjord valley',
	body_markdown: '## The Pitch\nWelcome to **Rattleguard**.<script>alert("xss")</script>',
	discord_invite_url: 'https://discord.gg/rattleguard',
	show_upcoming_sessions: true,
	show_factions: true,
	show_world_stats: true,
	show_how_it_works: true,
	upcoming_sessions: [
		{
			id: 1,
			name: 'First Finger Delve',
			session_date: '2026-12-10T19:00:00',
			status: 'Open',
			seats_taken: 2,
			max_players: 4,
			open_seats: 2,
			confirmed_mission_name: 'The Salt Mine'
		}
	],
	factions: [
		{
			faction_name: 'The Lamplighters',
			color: '#D4A853',
			description: 'Tenders of the brazier ring.'
		}
	],
	world_stats: {
		active_characters: 8,
		discovered_hexes: 14,
		completed_sessions: 5,
		upcoming_sessions: 2
	},
	updated_at: '2026-12-01T12:00:00Z'
};

describe('CampaignLanding component', () => {
	test('renders hero image with LCP priority, sanitized markdown, teasers, and safe invite link', () => {
		const { container } = render(CampaignLanding, {
			landing: sampleLanding,
			isAuthenticated: false,
			hasCampaign: false
		});

		expect(
			screen.getByRole('heading', { level: 1, name: 'Rattleguard & The High Fjords' })
		).toBeInTheDocument();

		const heroImg = screen.getByRole('img', { name: 'Brazier wall overlooking the fjord valley' });
		expect(heroImg).toHaveAttribute('fetchpriority', 'high');
		expect(heroImg).not.toHaveAttribute('loading', 'lazy');

		expect(screen.getByRole('link', { name: /Login with Discord/i })).toBeInTheDocument();
		const inviteLink = screen.getByRole('link', { name: 'Join Discord Server' });
		expect(inviteLink).toHaveAttribute('href', 'https://discord.gg/rattleguard');

		expect(screen.getByText('First Finger Delve')).toBeInTheDocument();
		expect(screen.getByText('2 of 4 seats open')).toBeInTheDocument();
		expect(screen.getByText('The Salt Mine')).toBeInTheDocument();
		expect(screen.getByText('The Lamplighters')).toBeInTheDocument();
		expect(screen.getByText('14')).toBeInTheDocument();

		expect(container.innerHTML).toContain('<strong>Rattleguard</strong>');
		expect(container.innerHTML).not.toContain('<script>');
	});

	test('shows Go to Dashboard for authenticated campaign user, blocks unsafe invite URL, and hides disabled sections', () => {
		render(CampaignLanding, {
			landing: {
				...sampleLanding,
				discord_invite_url: 'javascript:alert(1)',
				show_upcoming_sessions: false,
				show_factions: false,
				show_world_stats: false,
				show_how_it_works: false
			},
			isAuthenticated: true,
			hasCampaign: true
		});

		expect(screen.getByRole('link', { name: 'Go to Dashboard' })).toHaveAttribute(
			'href',
			'/dashboard'
		);
		expect(screen.queryByRole('link', { name: /Login with Discord/i })).not.toBeInTheDocument();
		expect(screen.queryByRole('link', { name: 'Join Discord Server' })).not.toBeInTheDocument();
		expect(screen.queryByText('First Finger Delve')).not.toBeInTheDocument();
		expect(screen.queryByText('The Lamplighters')).not.toBeInTheDocument();
		expect(screen.queryByText('How West Marches Works')).not.toBeInTheDocument();
	});
});

describe('CampaignLanding getting started', () => {
	test('shows the walkthrough with the campaign invite, and the hero jumps to it', () => {
		render(CampaignLanding, { landing: sampleLanding });
		expect(
			screen.getByRole('heading', { name: 'From Zero to Your First Session' })
		).toBeInTheDocument();
		expect(screen.getByRole('link', { name: 'Accept the invite' })).toHaveAttribute(
			'href',
			'https://discord.gg/rattleguard'
		);
		expect(screen.getByRole('link', { name: 'How to Start' })).toHaveAttribute(
			'href',
			'#getting-started-heading'
		);
	});

	test('the DM can hide it', () => {
		render(CampaignLanding, { landing: { ...sampleLanding, show_how_it_works: false } });
		expect(screen.queryByRole('heading', { name: 'From Zero to Your First Session' })).toBeNull();
	});
});

describe('CampaignLanding cards and map', () => {
	test('renders people, places with map pins, gallery, and preview image overrides', () => {
		const { container } = render(CampaignLanding, {
			landing: {
				...sampleLanding,
				cards: [
					{
						id: 1,
						section: 'people',
						title: 'Bramwell',
						subtitle: 'Quartermaster',
						image_url: '/api/landing/by-slug/rattleguard/cards/1/image?v=1'
					},
					{
						id: 2,
						section: 'places',
						title: 'Highspire',
						body: 'Old money above the mist.',
						image_url: '/api/landing/by-slug/rattleguard/cards/2/image?v=1',
						image_alt: 'Highspire crest'
					},
					{ id: 3, section: 'gallery', title: 'The cliff-lift', image_url: null }
				],
				map: {
					name: 'The High Fjords',
					layer: 'topo',
					image_url: '/api/landing/by-slug/rattleguard/map-image?v=abc',
					bounds: { min_x: -500, min_y: -400, max_x: 500, max_y: 400 },
					hex_size: 60,
					pins: [
						{
							card_id: 2,
							title: 'Highspire',
							x: 0,
							y: 104,
							image_url: '/api/landing/by-slug/rattleguard/cards/2/image?v=1'
						}
					]
				}
			},
			imageSrcOverrides: { 1: 'blob:bramwell' }
		});

		expect(screen.getByRole('heading', { name: 'Faces in Town' })).toBeInTheDocument();
		expect(screen.getByRole('img', { name: 'Bramwell' })).toHaveAttribute('src', 'blob:bramwell');
		expect(screen.getByRole('img', { name: 'Highspire crest' }).getAttribute('src')).toMatch(
			/\/landing\/by-slug\/rattleguard\/cards\/2\/image\?v=1$/
		);
		expect(screen.getByText('The cliff-lift')).toBeInTheDocument();

		const mapSvg = screen.getByRole('img', { name: 'The High Fjords map: Highspire' });
		expect(mapSvg).toHaveAttribute('viewBox', '-500 -400 1000 800');
		const pin = container.querySelector('g[transform="translate(0 104)"]');
		expect(pin?.textContent).toContain('Highspire');
	});
});

describe('CampaignLanding build board', () => {
	test('shows funding projects with progress and lists built ones', () => {
		render(CampaignLanding, {
			landing: {
				...sampleLanding,
				cards: [
					{
						id: 1,
						section: 'projects',
						title: 'Barracks',
						subtitle: 'Funded by Wren, Brannoc',
						body: 'Defenders for the ring.',
						goal_gp: 500,
						funded_gp: 340
					},
					{
						id: 2,
						section: 'projects',
						title: 'Smithy',
						subtitle: 'Wren',
						goal_gp: 250,
						funded_gp: 250
					}
				]
			}
		});

		expect(
			screen.getByRole('heading', { name: `${sampleLanding.title} is building` })
		).toBeInTheDocument();
		const bar = screen.getByRole('progressbar', { name: 'Barracks: 340 of 500 gold' });
		expect(bar).toHaveAttribute('value', '340');
		expect(screen.getByText('340 / 500 gp')).toBeInTheDocument();
		expect(screen.getByText('Funded by Wren, Brannoc')).toBeInTheDocument();
		expect(screen.queryByRole('progressbar', { name: /Smithy/ })).not.toBeInTheDocument();
		expect(screen.getByText(/Smithy \(Wren\)/)).toBeInTheDocument();
	});

	test('hides the board when there are no projects', () => {
		render(CampaignLanding, { landing: sampleLanding });
		expect(screen.queryByRole('heading', { name: /is building/ })).not.toBeInTheDocument();
	});
});

describe('Root and /c/[slug] routes', () => {
	beforeEach(() => {
		vi.restoreAllMocks();
		(auth as unknown as { set: (v: unknown) => void }).set({
			isAuthenticated: false,
			token: null,
			user: null,
			campaign: null
		});
	});

	test('root route renders primary landing when configured', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockImplementation((url: string) => {
				if (url.endsWith('/landing/primary')) {
					return Promise.resolve({ ok: true, status: 200, json: async () => sampleLanding });
				}
				return Promise.resolve({
					ok: true,
					status: 200,
					json: async () => ({ dev_login_enabled: false })
				});
			})
		);

		render(HomePage);
		await waitFor(() =>
			expect(
				screen.getByRole('heading', { level: 1, name: 'Rattleguard & The High Fjords' })
			).toBeInTheDocument()
		);
	});

	test('root route falls back to default hero when no primary landing exists', async () => {
		vi.stubGlobal(
			'fetch',
			vi.fn().mockImplementation((url: string) => {
				if (url.endsWith('/landing/primary')) {
					return Promise.resolve({ ok: false, status: 404, json: async () => ({}) });
				}
				return Promise.resolve({
					ok: true,
					status: 200,
					json: async () => ({ dev_login_enabled: false })
				});
			})
		);

		render(HomePage);
		await waitFor(() =>
			expect(screen.getByRole('heading', { level: 1, name: /The Board/i })).toBeInTheDocument()
		);
	});

	test('/c/[slug] renders published page and 404 state cleanly', async () => {
		(page as unknown as { set: (v: unknown) => void }).set({
			params: { slug: 'rattleguard' },
			url: { pathname: '/c/rattleguard' }
		});
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValueOnce({
				ok: true,
				status: 200,
				json: async () => sampleLanding
			})
		);

		render(CampaignSlugPage);
		await waitFor(() =>
			expect(
				screen.getByRole('heading', { level: 1, name: 'Rattleguard & The High Fjords' })
			).toBeInTheDocument()
		);

		(page as unknown as { set: (v: unknown) => void }).set({
			params: { slug: 'missing-world' },
			url: { pathname: '/c/missing-world' }
		});
		vi.stubGlobal(
			'fetch',
			vi.fn().mockResolvedValueOnce({
				ok: false,
				status: 404,
				json: async () => ({ detail: 'Landing page not found.' })
			})
		);

		render(CampaignSlugPage);
		await waitFor(() =>
			expect(
				screen.getByRole('heading', { level: 1, name: 'Campaign Page Not Found' })
			).toBeInTheDocument()
		);
	});
});

describe('/admin/landing editor', () => {
	beforeEach(() => {
		vi.clearAllMocks();
		(auth as unknown as { set: (v: unknown) => void }).set({
			isAuthenticated: true,
			token: 'admin-jwt',
			user: { id: 1, username: 'DM', role: 'admin' },
			campaign: { id: 1, name: 'Rattleguard' }
		});
		vi.mocked(api).mockImplementation((method: string, path: string) => {
			if (method === 'GET' && path === '/landing/current') {
				return Promise.resolve({
					campaign_id: 1,
					campaign_name: 'Rattleguard',
					slug: '',
					is_published: false,
					is_primary: false,
					title: 'Rattleguard',
					tagline: '',
					has_hero_image: false,
					public_hero_image_url: null,
					hero_image_alt: '',
					body_markdown: '',
					discord_invite_url: '',
					show_upcoming_sessions: true,
					show_factions: true,
					show_world_stats: true,
					show_how_it_works: true,
					current_primary_campaign_name: null,
					updated_at: null
				});
			}
			if (method === 'PUT' && path === '/landing/current') {
				return Promise.resolve({
					campaign_id: 1,
					campaign_name: 'Rattleguard',
					slug: 'rattleguard',
					is_published: true,
					is_primary: true,
					title: 'Rattleguard & The High Fjords',
					tagline: 'Hold the ring.',
					has_hero_image: false,
					public_hero_image_url: null,
					hero_image_alt: null,
					body_markdown: 'Lore text',
					discord_invite_url: 'https://discord.gg/rattleguard',
					show_upcoming_sessions: true,
					show_factions: true,
					show_world_stats: true,
					show_how_it_works: true,
					current_primary_campaign_name: null,
					updated_at: '2026-12-01T12:00:00Z'
				});
			}
			return Promise.resolve(null);
		});
	});

	test('waits for the session to be restored before loading (hard refresh)', async () => {
		const setAuth = (auth as unknown as { set: (v: unknown) => void }).set;
		setAuth({ isAuthenticated: false, token: null, user: null, campaign: null });
		render(AdminLandingPage);
		expect(api).not.toHaveBeenCalled();

		setAuth({
			isAuthenticated: true,
			token: 'admin-jwt',
			user: { id: 1, username: 'DM', role: 'admin' },
			campaign: { id: 1, name: 'Rattleguard' }
		});
		await waitFor(() => expect(api).toHaveBeenCalledWith('GET', '/landing/current'));
	});

	test('validates missing slug when publishing and saves config via PUT /landing/current', async () => {
		render(AdminLandingPage);

		const slugInput = await waitFor(() => screen.getByLabelText(/Public URL Slug/i));
		const publishCheckbox = screen.getByLabelText('Publish public landing page');
		const primaryCheckbox = screen.getByLabelText(/Use as site homepage/i);
		const submitBtn = screen.getByRole('button', { name: 'Save Landing Page' });

		// Attempting to publish without a slug stops submission and announces error
		await fireEvent.click(publishCheckbox);
		await fireEvent.click(submitBtn);
		expect(
			await screen.findByText('A URL slug is required before publishing.')
		).toBeInTheDocument();
		expect(api).not.toHaveBeenCalledWith('PUT', '/landing/current', expect.anything());

		// Fill valid slug, primary checkbox, headline, and submit
		await fireEvent.input(slugInput, { target: { value: 'rattleguard' } });
		await fireEvent.click(primaryCheckbox);
		await fireEvent.input(screen.getByLabelText('Headline'), {
			target: { value: 'Rattleguard & The High Fjords' }
		});
		await fireEvent.click(submitBtn);

		await waitFor(() => {
			expect(api).toHaveBeenCalledWith(
				'PUT',
				'/landing/current',
				expect.objectContaining({
					slug: 'rattleguard',
					is_published: true,
					is_primary: true,
					title: 'Rattleguard & The High Fjords'
				})
			);
		});
		expect(
			await screen.findByText('Landing page saved and published at /c/rattleguard.')
		).toBeInTheDocument();
	});
});
