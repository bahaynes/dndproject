<script lang="ts">
	import { safeExternalUrl } from '$lib/utils/url';

	/** The campaign's Discord invite, when the DM has published one. */
	export let discordInviteUrl: string | null | undefined = null;
	export let headingId = 'getting-started-heading';

	$: invite = safeExternalUrl(discordInviteUrl);
</script>

<section aria-labelledby={headingId} class="panel space-y-5 p-6 sm:p-8">
	<div>
		<p class="section-label mb-1">New here?</p>
		<h2 id={headingId} class="text-2xl font-[var(--font-cinzel)] font-semibold text-base-content">
			From Zero to Your First Session
		</h2>
		<p class="mt-1 text-sm text-base-content/65">
			Six steps, about ten minutes, most of it building your character.
		</p>
	</div>

	<ol class="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">1</p>
			<h3 class="font-semibold text-base-content">Join the Discord server</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				{#if invite}
					<a
						href={invite}
						target="_blank"
						rel="noopener noreferrer"
						class="text-primary hover:underline">Accept the invite</a
					>. The table is organised there.
				{:else}
					Ask the DM for an invite. The table is organised there.
				{/if}
			</p>
		</li>
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">2</p>
			<h3 class="font-semibold text-base-content">Log in with Discord</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				Pick this campaign and press <strong>Join</strong>. Discord asks once to let the site read
				which servers and roles you have.
			</p>
		</li>
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">3</p>
			<h3 class="font-semibold text-base-content">Make your character</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				Build the sheet on D&amp;D Beyond (or wherever the DM says). Your first visit to the
				<strong>Dashboard</strong> asks for its name, class and sheet link; later edits live in
				<a href="/characters" class="text-primary hover:underline">My Characters</a>.
			</p>
		</li>
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">4</p>
			<h3 class="font-semibold text-base-content">Claim a seat</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				Under <strong>Play This Week</strong> on the Dashboard, or on
				<a href="/sessions" class="text-primary hover:underline">Sessions</a>, press
				<strong>I'm Playing</strong> on a session with open seats.
			</p>
		</li>
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">5</p>
			<h3 class="font-semibold text-base-content">Pick the job</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				Once seated, vote on the session card, or open
				<a href="/missions" class="text-primary hover:underline">Quests</a> and press
				<strong>Propose for Session</strong>. A hex on the
				<a href="/maps" class="text-primary hover:underline">map</a> works too.
			</p>
		</li>
		<li class="rounded-md border border-base-content/10 bg-base-300/40 p-4">
			<p class="stat-num text-xs text-primary">6</p>
			<h3 class="font-semibold text-base-content">Play, then cash in</h3>
			<p class="mt-1 text-sm leading-relaxed text-base-content/75">
				After the game the DM logs the recap. Write a field report, and spend your gold at the
				<a href="/store" class="text-primary hover:underline">Quartermaster</a>.
			</p>
		</li>
	</ol>
</section>
