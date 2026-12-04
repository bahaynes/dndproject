<script lang="ts">
	import { api } from '$lib/api';
	import { auth } from '$lib/auth';
	import GettingStarted from '$lib/components/GettingStarted.svelte';
	import PageHeader from '$lib/components/PageHeader.svelte';

	let campaignPage: { slug: string; title: string; discord_invite_url?: string | null } | null =
		null;
	let requested = false;
	// The Guide doubles as the way back to the campaign's public page once you're signed in.
	$: if ($auth.isAuthenticated && !requested) {
		requested = true;
		api('GET', '/landing/mine')
			.then((page) => (campaignPage = page))
			.catch(() => (campaignPage = null));
	}
</script>

<div class="page-container">
	<PageHeader
		title="Player Guide & Docs"
		subtitle="What is West Marches, and how do you use this hub to play?"
	>
		<div slot="actions" class="flex flex-wrap gap-2">
			{#if campaignPage}
				<a href="/c/{campaignPage.slug}" class="btn btn-outline btn-sm">{campaignPage.title} page</a
				>
			{/if}
			<a href="/dashboard" class="btn btn-primary btn-sm">Back to Dashboard</a>
		</div>
	</PageHeader>

	<div class="space-y-6">
		<section class="panel space-y-3 p-6">
			<p class="section-label">The Format</p>
			<h2 class="text-lg font-semibold text-base-content">What is West Marches?</h2>
			<p class="text-sm leading-relaxed text-base-content/80">
				West Marches is an open-table D&amp;D 5e campaign with no fixed weekly party. Anyone can
				play when their schedule lines up, and every expedition happens in the same persistent
				world.
			</p>
			<ul class="list-disc space-y-1.5 pl-5 text-sm text-base-content/75">
				<li>
					<strong>Drop-in, drop-out:</strong> Play when you're free; skip weeks without holding up the
					table.
				</li>
				<li>
					<strong>Player-driven exploration:</strong> The party chooses which quest or map hex to tackle.
				</li>
				<li>
					<strong>Persistent consequences:</strong> Time passes, hexes get discovered, and your GP &amp;
					XP stay with your character.
				</li>
			</ul>
		</section>

		<GettingStarted
			headingId="guide-getting-started"
			discordInviteUrl={campaignPage?.discord_invite_url}
		/>
	</div>
</div>
