# Connect your own Shopify shop

The app reads weekly visits, baskets, checkouts and orders by country, once when it starts and then every six hours. It asks one fixed question (see `backend/app/shopify.py`) and never writes. Free on every Shopify plan.

**Know this first:** Shopify only gives reports to apps that are also allowed to see customer data, even though this app never asks for any. So the keys are powerful. Keep them only in Codespaces secrets, and never in a chat, a file or a screenshot.

## In Shopify (about 10 minutes, done by the shop owner)

1. Open dev.shopify.com/dashboard and sign in with the shop owner's account. Make sure it is the organisation that owns the shop.
2. **Apps > Create app > Start from Dev Dashboard**. Name it `PA Intelligence` and press **Create**.
3. On **Versions**, choose the scope `read_reports` and nothing else. Leave the web addresses as they are. Press **Release**.
4. **Settings > Access requests > Protected customer data access > Manage**. Choose level 1, then name, email, phone and address, and press **Request access**. Shopify grants it straight away for an app on your own shop.
5. On the app's home page press **Install app** and choose your shop.
6. In **Settings**, find the **Client ID** and **Client secret** for the next part.

## In GitHub

Open github.com/settings/codespaces and add three secrets. For each one, give access to the private project only.

| Name | Value |
|---|---|
| `SHOPIFY_SHOP` | the name before `.myshopify.com` |
| `SHOPIFY_CLIENT_ID` | the Client ID |
| `SHOPIFY_CLIENT_SECRET` | the Client secret |

Then stop the codespace and start it again, and run `sh start.sh`. The shop's floor will say "Shopify is connected."

## To disconnect

Uninstall the app in Shopify admin (**Settings > Apps**), or delete the three secrets. The figures already read stay in the office.

Set `SHOPIFY_FLOOR` to use a different floor.
