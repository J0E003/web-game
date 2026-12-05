# Branching Strategy

We follow a lightweight Git flow:

- **main** – stable, production‑ready code. Deployed to the live host.
- **dev** – integration branch where features are merged after review.
- **feature/*** – individual feature branches created from `dev`.
- **bugfix/*** – bug‑fix branches created from `dev`.

When a feature or bugfix is complete, open a pull request to merge into `dev`. Periodically, `dev` is merged into `main` for a new release.
