// Deployed after import and acceptance. No credentials or provisioning operations.
Deno.serve(() => Response.json(
  {error:'Setup permanently disabled after acceptance'},
  {status:410,headers:{'Cache-Control':'no-store'}},
));
