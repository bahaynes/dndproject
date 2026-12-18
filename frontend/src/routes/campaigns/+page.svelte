<script lang="ts">
	import { onMount } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { API_BASE_URL } from '$lib/config';
	import { auth, login } from '$lib/auth';

	let myCampaigns: any[] = [];
	let availableCampaigns: any[] = [];
	let adminGuilds: any[] = [];
	let botInviteUrl = '';
	let loading = true;
	let globalToken = '';
	let discordToken = '';
	let error = '';
	let selectedCampaignId: number | null = null;
	let selectedGuildId: string | null = null;

	onMount(async () => {
		// Check for pending tokens (set by /login/callback after Discord OAuth)
		const tempGlobal = sessionStorage.getItem('pendingToken');
		const tempDiscord = sessionStorage.getItem('pendingDiscordToken');

		if (tempGlobal) {
			globalToken = tempGlobal;
			discordToken = tempDiscord || '';
		} else {
			// Check for existing authenticated session (switching campaigns)
			const authState = get(auth);
			if (authState.token) {
				globalToken = authState.token;
				// For authenticated users, we might not have a raw discord token anymore,
				// but the backend should know our discord ID.
				// However, the current endpoints require a discord token to hunt for guilds.
				// If we are just switching between *already joined* campaigns, we just need /campaigns/mine.
				// If we want to join *new* campaigns, we might need a re-auth flow or backend support.
				// For now, let's assume switching implies selecting from "My Campaigns" or public ones.
			} else {
				window.location.replace('/login');
				return;
			}
		}

		await loadCampaigns();
	});

	async function loadCampaigns() {
		loading = true;
		error = '';
		try {
			// 1. Fetch My Campaigns
			// Works with both temp Global Token (if scoped right) and User Token
			const myRes = await fetch(`${API_BASE_URL}/campaigns/mine`, {
				headers: { Authorization: `Bearer ${globalToken}` }
			});

			if (myRes.ok) {
				myCampaigns = await myRes.json();
			} else {
				// If my campaigns fails with 401, we might need to login again
				if (myRes.status === 401) {
					goto('/login', { replaceState: true });
					return;
				}
			}

			// 2. Fetch Available (Joinable) Campaigns
			// This endpoint requires a discord_token body.
			// If we are switching campaigns, we might not have it.
			// We should only call this if we have a discordToken (initial flow) OR if we update backend to not require it for auth'd users.
			// For now, let's only call it if we have a discordToken.
			if (discordToken) {
				const availRes = await fetch(`${API_BASE_URL}/campaigns/available`, {
					method: 'POST',
					headers: {
						Authorization: `Bearer ${globalToken}`,
						'Content-Type': 'application/json'
					},
					body: JSON.stringify({ discord_token: discordToken })
				});
				if (availRes.ok) availableCampaigns = await availRes.json();

				// 3. Admin Guilds (also needs discord token)
				const adminRes = await fetch(`${API_BASE_URL}/campaigns/discord/guilds`, {
					method: 'POST',
					headers: {
						Authorization: `Bearer ${globalToken}`,
						'Content-Type': 'application/json'
					},
					body: JSON.stringify({ discord_token: discordToken })
				});
				if (adminRes.ok) {
					adminGuilds = await adminRes.json();
					if (adminGuilds.length > 0) {
						try {
							const botRes = await fetch(`${API_BASE_URL}/campaigns/bot-invite-url`);
							if (botRes.ok) {
								const botData = await botRes.json();
								botInviteUrl = typeof botData?.url === 'string' ? botData.url : '';
							}
						} catch {
							// Bot invite link is optional
						}
					}
				}
			}
		} catch (e) {
			console.error(e);
			error = 'Failed to load campaigns.';
		} finally {
			loading = false;
		}
	}

	async function selectCampaign(campaignId: number) {
		selectedCampaignId = campaignId;
		error = '';
		try {
			const res = await fetch(`${API_BASE_URL}/campaigns/login`, {
				method: 'POST',
				headers: {
					Authorization: `Bearer ${globalToken}`,
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ campaign_id: campaignId })
			});

			if (res.ok) {
				const data = await res.json();
				const token = data.access_token;

				// Fetch User Profile with new Token
				const userRes = await fetch(`${API_BASE_URL}/auth/me`, {
					headers: { Authorization: `Bearer ${token}` }
				});
				if (!userRes.ok) {
					error = 'Failed to load user profile.';
					return;
				}
				const user = await userRes.json();

				// Final Login
				login(user, token, user.campaign);

				// Cleanup temp
				sessionStorage.removeItem('pendingToken');
				sessionStorage.removeItem('pendingDiscordToken');

				goto('/dashboard', { replaceState: true });
			} else if (res.status === 401) {
				sessionStorage.removeItem('pendingToken');
				sessionStorage.removeItem('pendingDiscordToken');
				goto('/login', { replaceState: true });
			} else {
				const err = await res.json().catch(() => ({}));
				error = err.detail || `Failed to login to campaign (${res.status}).`;
			}
		} catch (e) {
			error = 'Error selecting campaign.';
		}
	}

	async function joinCampaign(guildId: string) {
		selectedGuildId = guildId;
		error = '';
		try {
			const res = await fetch(`${API_BASE_URL}/campaigns/join`, {
				method: 'POST',
				headers: {
					Authorization: `Bearer ${globalToken}`,
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ discord_guild_id: guildId, discord_access_token: discordToken })
			});

			if (res.ok) {
				const data = await res.json();
				// Login directly
				const token = data.access_token;
				const userRes = await fetch(`${API_BASE_URL}/auth/me`, {
					headers: { Authorization: `Bearer ${token}` }
				});
				const user = await userRes.json();
				login(user, token, data.campaign);

				sessionStorage.removeItem('pendingToken');
				sessionStorage.removeItem('pendingDiscordToken');
				goto('/dashboard', { replaceState: true });
			} else {
				const err = await res.json();
				error = err.detail || 'Failed to join campaign.';
			}
		} catch (e) {
			error = 'Error joining campaign.';
		}
	}

	async function setupCampaign(guildId: string, name: string) {
		selectedGuildId = guildId;
		error = '';
		try {
			const res = await fetch(`${API_BASE_URL}/campaigns/setup`, {
				method: 'POST',
				headers: {
					Authorization: `Bearer ${globalToken}`,
					'Content-Type': 'application/json'
				},
				body: JSON.stringify({ discord_guild_id: guildId, name: name })
			});

			if (res.ok) {
				const data = await res.json();
				const token = data.access_token;
				const user = data.user;

				// Login directly
				login(user, token, data.campaign);

				// Cleanup temp
				sessionStorage.removeItem('pendingToken');
				sessionStorage.removeItem('pendingDiscordToken');

				goto('/dashboard', { replaceState: true });
			} else {
				const err = await res.json();
				error = err.detail || 'Setup failed';
			}
		} catch (e) {
			error = 'Error setting up campaign';
		}
	}
</script>

<svelte:head>
	<title>Select Campaign — West Marches</title>
</svelte:head>

<div class="container mx-auto p-8">
	<h1 class="mb-8 text-3xl font-bold">Select Campaign</h1>

	{#if error}
		<div role="alert" class="mb-4 alert alert-error">
			{error}
		</div>
	{/if}

	{#if loading}
		<p>Loading...</p>
	{:else}
		<!-- My Campaigns -->
		<div class="mb-8">
			<h2 class="mb-4 text-xl font-semibold">My Campaigns</h2>
			{#if myCampaigns.length === 0}
				<p class="text-base-content/60">You are not part of any campaigns yet.</p>
			{:else}
				<div class="grid grid-cols-1 gap-4 md:grid-cols-3">
					{#each myCampaigns as camp}
						<button
							on:click={() => selectCampaign(camp.id)}
							aria-pressed={selectedCampaignId === camp.id}
							class="block w-full cursor-pointer rounded border bg-base-200 p-6 text-left shadow transition hover:border-primary/50 hover:shadow-md active:border-primary active:ring-2 active:ring-primary/40 {selectedCampaignId ===
							camp.id
								? 'border-primary ring-2 ring-primary/40'
								: 'border-base-content/15'}"
						>
							<h3 class="text-lg font-bold">{camp.name}</h3>
							<p class="text-sm text-gray-500">Click to Play</p>
						</button>
					{/each}
				</div>
			{/if}
		</div>

		<!-- Joinable Campaigns -->
		<div class="mb-8">
			<h2 class="mb-4 text-xl font-semibold">Available to Join</h2>
			{#if !discordToken}
				<div class="alert flex items-center justify-between alert-info shadow-lg">
					<div>
						<span class="font-bold">Discord connection refreshed required.</span>
						<span class="block text-sm"
							>To see campaigns from your Discord servers, we need to check your current guilds.</span
						>
					</div>
					<a
						href="{API_BASE_URL}/auth/discord/login?return_to=/campaigns"
						class="btn btn-primary btn-sm">Connect Discord</a
					>
				</div>
			{:else if availableCampaigns.length === 0}
				<p class="text-base-content/60">No new campaigns found that match your Discord servers.</p>
			{:else}
				<div class="grid grid-cols-1 gap-4 md:grid-cols-3">
					{#each availableCampaigns as camp}
						<button
							on:click={() => joinCampaign(camp.discord_guild_id)}
							aria-pressed={selectedGuildId === camp.discord_guild_id}
							class="block w-full cursor-pointer rounded border bg-base-200 p-6 text-left shadow transition hover:border-primary/70 hover:shadow-md active:border-primary active:ring-2 active:ring-primary/40 {selectedGuildId ===
							camp.discord_guild_id
								? 'border-primary ring-2 ring-primary/40'
								: 'border-primary/40'}"
						>
							<h3 class="text-lg font-bold text-primary">{camp.name}</h3>
							<p class="text-sm text-primary/70">Click to Join</p>
						</button>
					{/each}
				</div>
			{/if}
		</div>

		<!-- Setup New Campaign (Admin Only) -->
		{#if adminGuilds.length > 0}
			<div class="mb-8 border-t pt-8">
				<h2 class="mb-4 text-xl font-semibold">Setup New Campaign</h2>
				<p class="mb-4 text-sm text-base-content/60">
					You have admin or GM rights on these Discord servers.
				</p>
				<div class="grid grid-cols-1 gap-4 md:grid-cols-3">
					{#each adminGuilds as guild}
						<!-- Filter out already setup guilds -->
						{#if !myCampaigns.find((c) => c.discord_guild_id === guild.id) && !availableCampaigns.find((c) => c.discord_guild_id === guild.id)}
							<button
								on:click={() => setupCampaign(guild.id, guild.name)}
								aria-pressed={selectedGuildId === guild.id}
								class="block w-full cursor-pointer rounded border bg-base-200 p-6 text-left shadow transition hover:border-primary/50 hover:shadow-md active:border-primary active:ring-2 active:ring-primary/40 {selectedGuildId ===
								guild.id
									? 'border-solid border-primary ring-2 ring-primary/40'
									: 'border-dashed border-base-content/20'}"
							>
								<h3 class="text-lg font-bold text-base-content">{guild.name}</h3>
								<p class="text-sm text-base-content/60">Initialize Campaign</p>
							</button>
						{/if}
					{/each}
				</div>
				{#if botInviteUrl}
					<div
						class="mt-6 flex flex-wrap items-center justify-between gap-4 rounded border border-base-content/15 bg-base-200 p-4"
					>
						<div>
							<p class="font-semibold">Optional: Invite the Discord Bot</p>
							<p class="text-sm text-base-content/60">
								Not required to run a campaign, but unlocks Discord role dropdowns in Campaign
								Settings and co-DM MCP OAuth.
							</p>
						</div>
						<a
							href={botInviteUrl}
							target="_blank"
							rel="noopener noreferrer"
							class="btn btn-sm btn-outline btn-primary"
						>
							Invite Bot to Discord
						</a>
					</div>
				{/if}
			</div>
		{/if}
	{/if}
</div>
