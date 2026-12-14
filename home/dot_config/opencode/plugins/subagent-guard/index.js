// OpenCode 2 checks `subagent` permissions, nesting depth, and that a resumed
// session is the caller's child. Two gaps remain, closed here:
// - Resuming a child under another agent name switches that session to the named
//   agent, so a planner's session could continue with coordinator permissions.
//   A resume must name the agent the session already runs.
// - The `model` argument would run a role on a model other than the one in its Claude Code agent file.
export default {
  id: "dotfiles.subagent-guard",
  async setup(ctx) {
    await ctx.tool.hook("execute.before", async (event) => {
      if (event.tool !== "subagent") return
      const input = event.input ?? {}
      if (input.model !== undefined) {
        throw new Error("Subagent model override denied. Each role runs on its configured model.")
      }
      if (input.sessionID === undefined) return
      let child
      try {
        child = await ctx.session.get({ sessionID: input.sessionID })
      } catch {
        throw new Error("Subagent resume denied")
      }
      if (child?.parentID !== event.sessionID || child?.agent !== input.agent) {
        throw new Error("Subagent resume denied. Resume a child session with the agent it already runs.")
      }
    })
  },
}
