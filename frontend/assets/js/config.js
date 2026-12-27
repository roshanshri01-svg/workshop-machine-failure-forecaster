/* Workshop Machine Failure Forecaster — Frontend Configuration */
window.WMFF_CONFIG = Object.freeze({
  appName: "Workshop Machine Failure Forecaster",
  apiBaseUrl: "/api",
  requestTimeoutMs: 12000,
  maxUploadBytes: 10 * 1024 * 1024,
  allowedUploadExtension: ".csv",
  palette: Object.freeze({
    navy: "#101B2D",
    blue: "#246BCE",
    steel: "#64748B",
    offWhite: "#F8FAFC",
    amber: "#F4B740",
    red: "#DC4545",
    green: "#27976A",
  }),
  stage5Limits: Object.freeze(
    "NASA IMS laboratory endurance rig (constant 2,000 RPM, 6,000 lbs radial load, vibration only; temperature and motor current unavailable/NULL). " +
      "Only 4 documented failed bearings exist across 3 test sessions: RUL estimates saturate at 341.27 h on IMS_SET_3 (MAE 291.97 h) and are unvalidated on the 8 non-failed sibling bearings. " +
      "Shared-shaft vibration coupling can elevate alerts on adjacent non-failed bearings."
  ),
});
