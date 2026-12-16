--!strict
-- Copy to AnalyticsList.luau and name your own steps. The onboarding steps follow the playbook's first visit
-- (playbook/workflows/39-analytics-and-onboarding.md).
return {
  onboarding = { "joined", "first_action", "first_reward", "first_upgrade", "second_loop", "first_rebirth" },
  funnels = {
    shop = { "opened_shop", "viewed_item", "prompted", "bought" },
  },
  currencies = { "Coins" },
  events = { "code_redeemed", "session_seconds" },
  codes = { "RELEASE", "TIKTOK1" },
}
