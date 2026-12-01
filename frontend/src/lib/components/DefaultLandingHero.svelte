<script lang="ts">
	import { onMount } from 'svelte';
	import { get } from 'svelte/store';
	import { goto } from '$app/navigation';
	import { auth } from '$lib/auth';
	import { API_BASE_URL } from '$lib/config';
	import DevLoginPanel from '$lib/components/DevLoginPanel.svelte';

	export let redirectOnAuth = true;

	$: if (redirectOnAuth && $auth.isAuthenticated && $auth.campaign) {
		goto('/dashboard');
	}

	onMount(() => {
		if (!redirectOnAuth) return;
		const authState = get(auth);
		if (authState.isAuthenticated && authState.campaign) {
			goto('/dashboard');
		}
	});
</script>

<div class="flex min-h-[calc(100vh-64px)] items-center justify-center bg-base-100">
	<div
		class="mx-auto w-full max-w-5xl px-6 py-24 text-center xl:max-w-screen-xl 2xl:max-w-screen-2xl"
	>
		<h1
			class="mb-8 text-6xl leading-tight font-[var(--font-cinzel)] font-bold text-primary md:text-8xl 2xl:text-9xl"
		>
			The Board<br />Awaits.
		</h1>

		<p
			class="mx-auto mb-16 max-w-2xl text-lg leading-relaxed text-base-content/60 md:text-xl 2xl:max-w-4xl 2xl:text-2xl"
		>
			Claim a seat at an open table, vote on quests or hexes,<br class="hidden md:block" />
			and explore a persistent West Marches world.
		</p>

		<div class="flex flex-col items-center justify-center gap-4 sm:flex-row">
			<a
				href="{API_BASE_URL}/auth/discord/login"
				data-sveltekit-reload
				class="btn gap-3 px-14 font-bold text-white shadow-2xl btn-lg"
				style="background-color: #5865F2; border-color: #5865F2;"
			>
				<svg
					aria-hidden="true"
					class="h-6 w-6"
					fill="currentColor"
					viewBox="0 0 127.14 96.36"
					xmlns="http://www.w3.org/2000/svg"
				>
					<path
						d="M107.7,8.07A105.15,105.15,0,0,0,81.47,0a72.06,72.06,0,0,0-3.36,6.83A97.68,97.68,0,0,0,49,6.83,72.37,72.37,0,0,0,45.64,0,105.89,105.89,0,0,0,19.39,8.09C2.79,32.65-1.71,56.6.54,80.21h0A105.73,105.73,0,0,0,32.71,96.36,77.7,77.7,0,0,0,39.6,85.25a68.42,68.42,0,0,1-10.85-5.18c.91-.66,1.8-1.34,2.66-2a75.57,75.57,0,0,0,64.32,0c.87.71,1.76,1.39,2.66,2a68.68,68.68,0,0,1-10.87,5.19,77,77,0,0,0,6.89,11.1A105.25,105.25,0,0,0,126.6,80.22h0C129.24,52.84,122.09,29.11,107.7,8.07ZM42.45,65.69C36.18,65.69,31,60,31,53s5-12.74,11.43-12.74S54,46,53.89,53,48.84,65.69,42.45,65.69Zm42.24,0C78.41,65.69,73.25,60,73.25,53s5-12.74,11.44-12.74S96.23,46,96.12,53,91.08,65.69,84.69,65.69Z"
					/>
				</svg>
				Login with Discord
			</a>
			<a href="/docs" class="btn btn-outline btn-lg">How It Works</a>
		</div>

		<DevLoginPanel />
	</div>
</div>
