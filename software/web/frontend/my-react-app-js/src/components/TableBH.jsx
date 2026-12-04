import data from "../../public/dummy_data.json";
import { LineChart, Line, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer } from 'recharts';

import SensorTable from "./SensorTable";

const COLUMNS = [{ key: "lux", label: "Lux (lx)" }];

// renders table via sensor table
function TableBH() {
  return <SensorTable type="bh1750" columns={COLUMNS} />;
}

//display the graphs of the read in data, disclaimer: from the JSON files
function GraphBH(){
  return (
  <div>
  <div style = {{width:'100%', height:300}}>
    <ResponsiveContainer width = "100%" height ="100%">
      <LineChart data = {data.bh1750.readings} margin ={{top:5, right: 30, left: 20, bottom:5}}>
        <CartesianGrid strokeDasharray="3 3"/>
          <XAxis dataKey="recorded_at"/>
          <YAxis/>
          <Tooltip/>
          <Legend/>
          <Line type = "monotone" dataKey="lux" stroke="#8884d8" activeDot={{r:8}}/>
      </LineChart>
    </ResponsiveContainer>
  </div>
  </div>);
}

// displays 2 seperate tables, one with the header and one with the actual data entries
export default function BH(){
  return (
    <div>
      <GraphBH />
      <TableBH />
    </div>
  );
}