# Production activation boundaries

This public reference describes the safety requirements for deployments. The operator's deployment checklist is maintained separately.

- Review [the security policy](../SECURITY.md) before enabling external actions. Use test credentials and simulated transactions for demonstrations.
- Keep live payment configuration, customer records and production credentials outside the repository.
- Verify access controls and test webhook handling in an isolated environment. A successful local test does not authorize production activation.
- The owner must approve any live billing or outbound action.
