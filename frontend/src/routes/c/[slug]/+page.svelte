<script lang="ts">
	import { onMount } from 'svelte';
	import { page } from '$app/stores';
	import { auth } from '$lib/auth';
	import { API_BASE_URL } from '$lib/config';
	import CampaignLanding from '$lib/components/CampaignLanding.svelte';
	import LoadingSpinner from '$lib/components/LoadingSpinner.svelte';
	import type { PublicLandingPage } from '$lib/types';

	let slug = '';
	let loading = true;
	let notFound = false;
	let error = '';
	let landing: PublicLandingPage | null = null;
	let lastSlug = '';
	let requestSeq = 0;

	onMount(() => {
		return page.subscribe(($p) => {
			const nextSlug = $p?.params?.slug ?? '';
			slug = nextSlug;
			if (!nextSlug) {
				lastSlug = '';
				loading = false;
				notFound = true;
				landing = null;
				error = '';
				return;
			}
			if (nextSlug !== lastSlug) {
				lastSlug = nextSlug;
				void loadLanding(nextSlug);
			}
		});
	});

	async function loadLanding(targetSlug: string) {
		const seq = ++requestSeq;
		loading = true;
		notFound = false;
		error = '';
		landing = null;

		try {
			const res = await fetch(`${API_BASE_URL}/landing/by-slug/${encodeURIComponent(targetSlug)}`);
			if (seq !== requestSeq) return;
			if (res.status === 404) {
				notFound = true;
			} else if (!res.ok) {
				error = `Failed to load campaign landing page (${res.status}).`;
			} else {
				const body = await res.json();
				if (seq === requestSeq) landing = body;
			}
		} catch {
			if (seq !== requestSeq) return;
			error = 'Unable to connect to the server to load this campaign page.';
		} finally {
			if (seq === requestSeq) {
				loading = false;
			}
		}
	}
</script>

{#if loading}
	<div class="page-container">
		<LoadingSpinner size="lg" />
	</div>
{:else if notFound}
	<div class="page-container">
		<div class="panel mx-auto max-w-xl space-y-4 p-8 text-center">
			<h1 class="text-2xl font-[var(--font-cinzel)] font-bold text-primary">
				Campaign Page Not Found
			</h1>
			<p class="text-sm text-base-content/70">
				This campaign landing page either does not exist or has not been published yet.
			</p>
			<div class="flex flex-wrap justify-center gap-3 pt-2">
				<a href="/" class="btn btn-primary btn-sm">Go Home</a>
				<a href="/docs" class="btn btn-outline btn-sm">Player Guide</a>
			</div>
		</div>
	</div>
{:else if error}
	<div class="page-container">
		<div role="alert" class="mx-auto alert max-w-xl justify-between text-sm alert-error">
			<span>{error}</span>
			<button type="button" class="btn btn-sm" on:click={() => loadLanding(slug)}>Retry</button>
		</div>
	</div>
{:else if landing}
	<CampaignLanding
		{landing}
		isAuthenticated={$auth.isAuthenticated}
		hasCampaign={Boolean($auth.campaign)}
	/>
{/if}
