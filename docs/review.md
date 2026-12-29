# Review

Use this to review your own work, another agent's work or a pull request.
Read the whole diff and the code that calls it.  Report problems only, each with its file, line and effect.

Check that the change:

1. Follows the [architecture](architecture.md), above all
   [what is common and what belongs to a model](architecture.md#what-is-common-and-what-belongs-to-a-model).
2. Matches the reference, as the [agent rules](../AGENTS.md#models-and-shared-code) require.
   If you cannot see the reference, say it was not checked.
3. Fixes the same fault everywhere it occurs and leaves nothing unused behind.
4. Follows the [naming rules](models.md#names), [code standards](../CONTRIBUTING.md#code-standards) and
   [test rules](../CONTRIBUTING.md#tests).
5. Keeps private material out, as the [public communication rules](../AGENTS.md#public-communication) require.

End with **accept**, **accept with changes** or **reject**, and say what you could not check.
