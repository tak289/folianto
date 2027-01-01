<!--
	Administration: the groups that give users access to libraries.
-->
<script lang="ts">
	import { api, call, type Group } from '#lib/api/client.ts';
	import type { Attempt } from '#lib/attempt.ts';

	interface Props {
		groups: Group[];
		attempt: Attempt;
	}

	let { groups, attempt }: Props = $props();

	let groupName = $state('');

	async function createGroup(event: SubmitEvent): Promise<void> {
		event.preventDefault();
		if (
			await attempt(
				() =>
					call(
						api.POST('/api/v1/groups', { body: { name: groupName, description: '' } })
					),
				`Group “${groupName}” created.`
			)
		) {
			groupName = '';
		}
	}

	function deleteGroup(group: Group): void {
		if (!confirm(`Delete group “${group.name}”? Its members lose access to its libraries.`))
			return;
		void attempt(
			() =>
				call(
					api.DELETE('/api/v1/groups/{group_id}', {
						params: { path: { group_id: group.id } }
					})
				),
			`Group “${group.name}” deleted.`
		);
	}
</script>

<section>
	<h2>Groups</h2>
	<p class="muted">Groups get read access to libraries; users can be in several groups.</p>
	<ul>
		{#each groups as group (group.id)}
			<li>
				{group.name}
				<button class="link" onclick={() => deleteGroup(group)}>delete</button>
			</li>
		{/each}
	</ul>
	<form class="row" onsubmit={createGroup}>
		<input bind:value={groupName} required placeholder="Group name" aria-label="Group name" />
		<button>Create group</button>
	</form>
</section>
