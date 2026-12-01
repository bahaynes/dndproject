<script lang="ts">
	import { onMount } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { auth } from '$lib/auth';
	import { API_BASE_URL } from '$lib/config';
	import CampaignLanding from '$lib/components/CampaignLanding.svelte';
	import DefaultLandingHero from '$lib/components/DefaultLandingHero.svelte';
	import DevLoginPanel from '$lib/components/DevLoginPanel.svelte';
	import type { PublicLandingPage } from '$lib/types';

	let loadingPrimary = true;
	let primaryLanding: PublicLandingPage | null = null;

	$: if ($auth.isAuthenticated && $auth.campaign) {
		goto('/dashboard');
	}

	onMount(async () => {
		const authState = get(auth);
		if (authState.isAuthenticated && authState.campaign) {
			goto('/dashboard');
			return;
		}

		try {
			const res = await fetch(`${API_BASE_URL}/landing/primary`);
			if (res.ok) {
				primaryLanding = await res.json();
			}
		} catch {
			primaryLanding = null;
		} finally {
			loadingPrimary = false;
		}
	});
</script>

{#if loadingPrimary}
	<div class="min-h-[calc(100vh-64px)] bg-base-100" aria-busy="true"></div>
{:else if primaryLanding}
	<CampaignLanding
		landing={primaryLanding}
		isAuthenticated={$auth.isAuthenticated}
		hasCampaign={Boolean($auth.campaign)}
	/>
	<div class="mx-auto max-w-5xl px-6 pb-12">
		<DevLoginPanel />
	</div>
{:else}
	<DefaultLandingHero />
{/if}
