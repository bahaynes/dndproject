<script lang="ts">
	import { onMount } from 'svelte';
	import { goto } from '$app/navigation';
	import { login } from '$lib/auth';
	import { API_BASE_URL } from '$lib/config';

	let isDev = false;
	let devLoading = false;
	let devError = '';

	onMount(async () => {
		try {
			const res = await fetch(`${API_BASE_URL}/auth/dev-status`);
			if (res.ok) {
				const data = await res.json();
				isDev = Boolean(data.dev_login_enabled);
			}
		} catch {
			isDev = false;
		}
	});

	async function handleDevLogin(role: 'player' | 'admin') {
		devLoading = true;
		devError = '';
		try {
			const payload =
				role === 'admin'
					? { discord_id: 'e2e_admin_001', username: 'Dev DM', role: 'admin' }
					: { discord_id: 'e2e_player_001', username: 'Dev Player', role: 'player' };

			const tokenRes = await fetch(`${API_BASE_URL}/auth/dev-token`, {
				method: 'POST',
				headers: { 'Content-Type': 'application/json' },
				body: JSON.stringify(payload)
			});

			if (!tokenRes.ok) {
				const err = await tokenRes.json().catch(() => ({}));
				devError = err.detail || `Dev login failed (${tokenRes.status}).`;
				return;
			}

			const { access_token } = await tokenRes.json();
			const userRes = await fetch(`${API_BASE_URL}/auth/me`, {
				headers: { Authorization: `Bearer ${access_token}` }
			});

			if (!userRes.ok) {
				devError = 'Failed to load dev user profile.';
				return;
			}

			const user = await userRes.json();
			login(user, access_token, user.campaign);
			goto('/dashboard');
		} catch {
			devError = 'Error connecting to dev login endpoint.';
		} finally {
			devLoading = false;
		}
	}
</script>

{#if isDev}
	<div class="mx-auto mt-10 max-w-sm border-t border-base-content/15 pt-6 text-center">
		<p class="mb-3 text-xs font-semibold tracking-wider text-base-content/50 uppercase">
			Dev Login (No Discord Required)
		</p>
		{#if devError}
			<div role="alert" class="mb-3 alert py-2 text-left text-sm alert-error">
				{devError}
			</div>
		{/if}
		<div class="grid grid-cols-2 gap-3">
			<button
				type="button"
				disabled={devLoading}
				on:click={() => handleDevLogin('player')}
				class="btn btn-outline btn-sm"
			>
				Dev Player
			</button>
			<button
				type="button"
				disabled={devLoading}
				on:click={() => handleDevLogin('admin')}
				class="btn btn-outline btn-sm btn-secondary"
			>
				Dev DM (Admin)
			</button>
		</div>
	</div>
{/if}
