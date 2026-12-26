# Intentionally no models here.
# `dashboard` is an aggregation-only app: its views (added in the API
# build step) query Inspection/Product/ComplianceCheck/Violation directly
# to compute dashboard metrics. Keeping it model-free avoids duplicating
# data that already lives in those apps.
