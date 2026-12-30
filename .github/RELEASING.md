# Releasing

Every release is a tag. Pushing it runs [`workflows/release.yml`](workflows/release.yml), which waits for the admin's approval, then
publishes the Docker image and the release page.

- **Tags** are `vX.Y.Z`. Add `-rc.N` to try one first: `v0.2.0-rc.1` becomes a pre-release and doesn't move the image's `latest`.
- **Never move or reuse a published tag.** Fix it and use the next number.

## Steps

1. Merge everything to `main` and wait for its CI to pass.
2. Tag it and push the tag:

   ```bash
   git switch main && git pull
   git tag -a v0.1.0 -m "v0.1.0"
   git push origin v0.1.0
   ```

3. Approve the run in Actions.
4. Look at the release page and start the image once with the command on it. The list of changes comes from the pull request titles.

## What is checked before publishing

- The tag is a version, its commit is on `main`, and all of CI passed for that commit.
- The image starts and serves the page.
- The tag hasn't moved since.

## Repository settings this relies on

- **Environment `release`**, with the admin as required reviewer, and only for tags `v*`.
- **Ruleset for tags `v*`:** only the admin can create, move or delete them.
- **The package is public.** GitHub makes a new package private: after the first release, set
  `split-flap-calibrator` to public in its package settings, once.
