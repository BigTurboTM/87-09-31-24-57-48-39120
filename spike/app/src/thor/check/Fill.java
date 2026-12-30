package thor.check;

import android.app.assist.AssistStructure;
import android.os.CancellationSignal;
import android.service.autofill.*;
import android.util.Log;
import android.view.autofill.*;
import android.widget.RemoteViews;
import java.util.*;

/** Throwaway: a password manager. */
public class Fill extends AutofillService {
    static void look(AssistStructure.ViewNode node, Map<String, AutofillId> found) {
        String[] hints = node.getAutofillHints();
        if (hints != null) for (String hint : hints) found.put(hint, node.getAutofillId());
        for (int i = 0; i < node.getChildCount(); i++) look(node.getChildAt(i), found);
    }
    @Override public void onFillRequest(FillRequest request, CancellationSignal signal, FillCallback callback) {
        Map<String, AutofillId> found = new HashMap<>();
        AssistStructure structure = request.getFillContexts().get(request.getFillContexts().size() - 1).getStructure();
        for (int i = 0; i < structure.getWindowNodeCount(); i++) look(structure.getWindowNodeAt(i).getRootViewNode(), found);
        Log.i("thorcheck", "fill " + found.keySet());
        if (!found.containsKey("password")) { callback.onSuccess(null); return; }
        AutofillId name = found.get("username"), secret = found.get("password");
        RemoteViews row = new RemoteViews(getPackageName(), android.R.layout.simple_list_item_1);
        row.setTextViewText(android.R.id.text1, "FILL ME IN");
        callback.onSuccess(new FillResponse.Builder()
            .addDataset(new Dataset.Builder(row).setValue(name, AutofillValue.forText("shan")).setValue(secret, AutofillValue.forText("filled")).build())
            .setSaveInfo(new SaveInfo.Builder(SaveInfo.SAVE_DATA_TYPE_PASSWORD, new AutofillId[] {name, secret}).setFlags(SaveInfo.FLAG_SAVE_ON_ALL_VIEWS_INVISIBLE).build()).build());
    }
    @Override public void onSaveRequest(SaveRequest request, SaveCallback callback) { Log.i("thorcheck", "SAVED"); callback.onSuccess(); }
}
