using System.IO;
using System.Linq;
using System.Text;
using UnityEditor;
using UnityEngine;

// Put the exported .fbx files in the Assets folder of an empty Unity 2022.3 project and run
//   Unity -batchmode -nographics -projectPath <project> -executeMethod VelvetCheck.Run -quit
// Imports the velvet garment FBX as Unity does for a VRChat avatar part and checks the skinned mesh:
// bones, weights (influences per vertex, sums), rest bounds, then poses Upper_arm.L 45 deg and Spine 20 deg and bakes.
public static class VelvetCheck
{
    public static void Run()
    {
        var sb = new StringBuilder();
        foreach (var path in Directory.GetFiles("Assets", "*.fbx"))
        {
            var p = path.Replace("\\", "/");
            AssetDatabase.ImportAsset(p, ImportAssetOptions.ForceUpdate);
            var imp = (ModelImporter)AssetImporter.GetAtPath(p);
            sb.AppendLine($"file {p} animationType {imp.animationType} skinWeights {imp.skinWeights} clips {imp.importedTakeInfos.Length}");
            var go = AssetDatabase.LoadAssetAtPath<GameObject>(p);
            var inst = (GameObject)Object.Instantiate(go);
            foreach (var smr in inst.GetComponentsInChildren<SkinnedMeshRenderer>())
            {
                var m = smr.sharedMesh;
                var bpv = m.GetBonesPerVertex();
                var bw = m.GetAllBoneWeights();
                int maxInf = 0, idx = 0, zero = 0;
                float maxErr = 0;
                for (int v = 0; v < m.vertexCount; v++)
                {
                    int n = bpv[v];
                    maxInf = Mathf.Max(maxInf, n);
                    float s = 0;
                    for (int k = 0; k < n; k++) s += bw[idx + k].weight;
                    idx += n;
                    if (n == 0) zero++;
                    maxErr = Mathf.Max(maxErr, Mathf.Abs(s - 1));
                }
                var rest = new Mesh();
                smr.BakeMesh(rest, true);
                var bones = smr.bones;
                int posed = 0;
                foreach (var b in bones)
                {
                    if (b == null) continue;
                    if (b.name == "Upper_arm.L") { b.localRotation = b.localRotation * Quaternion.Euler(0, 0, 45); posed++; }
                    if (b.name == "Spine") { b.localRotation = b.localRotation * Quaternion.Euler(20, 0, 0); posed++; }
                }
                var pose = new Mesh();
                smr.BakeMesh(pose, true);
                var v0 = rest.vertices; var v1 = pose.vertices; var tri = m.triangles;
                float moved = 0; int nan = 0;
                for (int i = 0; i < v1.Length; i++)
                {
                    if (float.IsNaN(v1[i].x) || float.IsInfinity(v1[i].x)) nan++;
                    moved = Mathf.Max(moved, (v1[i] - v0[i]).magnitude);
                }
                var ratios = new System.Collections.Generic.List<float>();
                for (int t = 0; t < tri.Length; t += 3)
                    for (int e = 0; e < 3; e++)
                    {
                        int a = tri[t + e], c = tri[t + (e + 1) % 3];
                        float l0 = (v0[a] - v0[c]).magnitude;
                        if (l0 > 0.005f) ratios.Add((v1[a] - v1[c]).magnitude / l0);
                    }
                ratios.Sort();
                float p99 = ratios.Count > 0 ? ratios[(int)(0.99 * (ratios.Count - 1))] : 0, mx = ratios.Count > 0 ? ratios[ratios.Count - 1] : 0;
                var bb = rest.bounds;
                sb.AppendLine($"smr {smr.name} vertices {m.vertexCount} bones {bones.Length} null_bones {bones.Count(b => b == null)} root {(smr.rootBone ? smr.rootBone.name : "none")} maxInfluences {maxInf} unweighted {zero} maxSumErr {maxErr:E2}");
                sb.AppendLine($"  rest bounds min {bb.min.x:F4} {bb.min.y:F4} {bb.min.z:F4} max {bb.max.x:F4} {bb.max.y:F4} {bb.max.z:F4}");
                sb.AppendLine($"  posed bones {posed} moved max {moved:F4} nan {nan} edge ratio p99 {p99:F3} max {mx:F3}");
                sb.AppendLine($"  materials {string.Join(",", smr.sharedMaterials.Select(x => x ? x.name : "null"))} submeshes {m.subMeshCount} uv {m.uv.Length} normals {m.normals.Length}");
            }
            Object.DestroyImmediate(inst);
        }
        File.WriteAllText("velvet_unity_check.txt", sb.ToString());
        Debug.Log("VELVET_CHECK_DONE\n" + sb);
    }
}
