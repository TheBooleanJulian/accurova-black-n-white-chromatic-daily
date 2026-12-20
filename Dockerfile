# Lambda container image for the ABCD webhook transport.
# Build/deploy via AWS SAM (see template.yaml): `sam build && sam deploy`.
FROM public.ecr.aws/lambda/python:3.12

# Runtime dependencies only (no pytest / polling transport extras).
COPY requirements-lambda.txt .
RUN pip install --no-cache-dir -r requirements-lambda.txt

# Application code + assets (real binaries are committed in the tree;
# tools/materialize_assets.py remains as a no-op safety net).
COPY bot.py colors.py config.py layout.py processor.py version.py lambda_handler.py ./
COPY assets/ ./assets/
COPY tools/ ./tools/

CMD ["lambda_handler.handler"]
