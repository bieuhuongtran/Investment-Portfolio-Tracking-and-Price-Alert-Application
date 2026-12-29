# TV2 PriceCollector deployment and rollback

No AWS deployment was performed while preparing this change. Run these steps
from an authorized TV2 AWS CLI profile or TV2 CloudShell session in
`us-east-1`. Do not use TV1 credentials. Stop if the identity or function
configuration does not match the expected TV2 target.

## 1. Verify identity and function

PowerShell:

```powershell
$identity = aws sts get-caller-identity --region us-east-1 --output json |
  ConvertFrom-Json
if ($identity.Account -ne "184727897271") {
  throw "Wrong AWS account. Stop before making changes."
}
$identity | Select-Object Account, Arn

$function = aws lambda get-function-configuration `
  --function-name TV2-PriceCollector `
  --region us-east-1 `
  --output json | ConvertFrom-Json
$function | Select-Object FunctionName, Runtime, Handler, Architectures,
  LastUpdateStatus
if ($function.FunctionName -ne "TV2-PriceCollector" -or
    $function.Runtime -ne "python3.13" -or
    $function.Handler -ne "backend.collector.collector_lambda.lambda_handler") {
  throw "Function name, runtime, or handler differs from the reviewed target. Stop."
}
```

Python 3.13 and the handler above come from the repository's existing Week 2
deployment record. The live configuration check is mandatory before update.

## 2. Back up the current package

```powershell
$backup = Join-Path $env:TEMP ("TV2-PriceCollector-before-week4-" +
  (Get-Date -Format "yyyyMMdd-HHmmss") + ".zip")
$downloadUrl = aws lambda get-function `
  --function-name TV2-PriceCollector `
  --region us-east-1 `
  --query "Code.Location" `
  --output text
Invoke-WebRequest -Uri $downloadUrl -OutFile $backup
Get-FileHash -LiteralPath $backup -Algorithm SHA256
```

Keep the resulting backup path and hash for rollback. Do not print or share the
temporary signed download URL.

## 3. Build the package for the Lambda runtime

From the repository root:

```powershell
.\scripts\package_tv2_price_collector.ps1
$package = (Resolve-Path `
  .\lambda_build\tv2_price_collector\TV2-PriceCollector.zip).Path
Get-FileHash -LiteralPath $package -Algorithm SHA256
```

The script installs the pinned collector dependencies as Python 3.13 Linux
x86_64 wheels, stages the `backend` package, removes staged bytecode, and
creates the zip. It does not read `.env` or AWS credentials.

## 4. Update and wait

Only after the identity and function checks above pass:

```powershell
aws lambda update-function-code `
  --function-name TV2-PriceCollector `
  --zip-file "fileb://$package" `
  --region us-east-1
aws lambda wait function-updated-v2 `
  --function-name TV2-PriceCollector `
  --region us-east-1
```

Re-run `get-function-configuration` and confirm `LastUpdateStatus` is
`Successful` before invoking.

## 5. Invoke and inspect the result

```powershell
$responseFile = Join-Path $env:TEMP "TV2-PriceCollector-week4-response.json"
$invokeMetadata = aws lambda invoke `
  --function-name TV2-PriceCollector `
  --region us-east-1 `
  --cli-binary-format raw-in-base64-out `
  --payload '{}' `
  $responseFile | ConvertFrom-Json
if ($invokeMetadata.FunctionError) {
  throw "Lambda invocation reported a function error. Inspect CloudWatch Logs."
}
$collectorResponse = Get-Content -LiteralPath $responseFile -Raw |
  ConvertFrom-Json
$collectorResponse
```

`statusCode=200` means no collection failures, skipped LatestPrices writes, or
quote conflicts were reported. `207` means the response body must be checked:
fetch success is reported separately from `latest_price_written`,
`latest_price_outcomes`, `latest_price_skipped`, and conflicts. Treat `500` or
an invocation error as failed and inspect the logs.

## 6. Verify the two rows and logs

```powershell
aws dynamodb get-item `
  --table-name LatestPrices `
  --key '{"asset_id":{"S":"stock:AAPL"}}' `
  --consistent-read `
  --region us-east-1 `
  --output json

aws dynamodb get-item `
  --table-name LatestPrices `
  --key '{"asset_id":{"S":"crypto:BTC"}}' `
  --consistent-read `
  --region us-east-1 `
  --output json

aws logs tail /aws/lambda/TV2-PriceCollector --since 10m --region us-east-1
```

For each item, check `asset_id`, `price`, provider `timestamp`, and
`fetched_at`. The provider `timestamp` may remain unchanged for a repeated
stock quote. `fetched_at` must be a later UTC time after this successful
provider fetch. Confirm logs distinguish fetch success from LatestPrices write
outcomes; do not infer a write from a fetch count alone.

## 7. Roll back if required

Use the backup created in step 2:

```powershell
aws lambda update-function-code `
  --function-name TV2-PriceCollector `
  --zip-file "fileb://$backup" `
  --region us-east-1
aws lambda wait function-updated-v2 `
  --function-name TV2-PriceCollector `
  --region us-east-1
```

This procedure changes Lambda code only. It does not modify IAM, the
cross-account resource policy, EventBridge, DynamoDB schema, or TV1 resources.
