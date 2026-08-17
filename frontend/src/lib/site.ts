/**
 * Facts about the published site, in one place.
 *
 * `isPublicSite` is a BUILD flag, not a runtime check, because NEXT_PUBLIC_
 * variables are inlined at build time. It is read as a constant everywhere so
 * server and client agree and hydration stays consistent.
 *
 * Why a dedicated flag rather than reusing `supabaseConfigured()`: the deployed
 * build happens to ship no Supabase environment, so the two are equivalent
 * TODAY, and gating on Supabase would need no new variable at all. It was
 * rejected because it overloads "auth is configured" to also mean "this is the
 * marketing build". Under that reading a stranger's fresh clone would see the
 * marketing shell until they set up Supabase, which contradicts docs/home.jpg,
 * and the day a Sign in door ships the deployed nav would silently flip to the
 * full workbench with no API behind it.
 */
export const IS_PUBLIC_SITE = process.env.NEXT_PUBLIC_PUBLIC_SITE === "1";

export const REPO_URL = "https://github.com/MichaelYeh507/edgeball";

/**
 * The borrowed work this project stands on. Acknowledged at the top of the
 * README per CLAUDE.md, and named on the site's footer too: the detector was
 * downloaded, not trained here, and the footer is where a visitor looks for
 * that. Never phrased so as to imply otherwise.
 */
export const CREDITS = [
  {
    what: "UpliftingTableTennis",
    who: "Kienzle, Ludwig, Lorenz, Satoh, Lienhart",
    where: "WACV 2026",
  },
  { what: "TrackNet", who: "yastrebksv", where: "" },
] as const;

/** The shipped models, named so nothing implies they were trained here. */
export const MODELS = ["segformerpp_b0", "keypointrcnn_resnet50_fpn"] as const;
